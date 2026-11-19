from collections import defaultdict
from datetime import date
from types import SimpleNamespace
import math
import unittest
from unittest.mock import MagicMock
from threading import Event
from time import perf_counter
import faiss
import numpy as np
import redis
from common.schema import RecommendRequest, RerankRequest
from rec_models.profile import prepare, persona_fit
from rec_models.candidate_service import generate, coverage_ids, user_vector, base_row
from rec_models.ranking_service import rank, minmax
from rec_models.rerank_bridge import exploration_slots, rerank, explore, diversity_guard, seed_for
from rec_models.bandit_store import BanditStore, Snapshot, ucb_values
from rec_models.recommend_service import RecommendService
from search_engine.config import DEFAULT_MODES


def fixture():
    registry = {"alpha":{"interest":{"top":8},"profile":{"personalization":2,"exploration":0}},
                "beta":{"interest":{"pants":4},"profile":{"price":3}}}
    items = {}
    for i in range(6):
        key = f"00{i}"
        items[key] = {"item_id":key,"category_l1":"top","category_l2":"shirt" if i<4 else "pants",
            "color":"black","brand":"b","gender":["men","women","unisex"][i%3],"fit":"regular",
            "curation_status":"rejected" if i==5 else "approved","curation_reasons":[],
            "is_new_item":i==1,"search_text":"linen shirt avoid" if i==1 else "shirt",
            "price":100+i*10,"registered_at":date(2026,1,i+1)}
    matrix = np.zeros((4,768),dtype=np.float32)
    for i in range(4):
        matrix[i,i] = 1
    index = faiss.IndexFlatIP(768);index.add(matrix)
    lookup = {f:defaultdict(list) for f in ("category_l2","category_l1","color","brand")}
    latest = sorted(items,reverse=True)
    for key in latest:
        for f in lookup:
            lookup[f][items[key][f]].append(key)
    return SimpleNamespace(registry=registry,items=items,latest=latest,lookup=lookup,
        ids=[f"00{i}" for i in range(4)],positions={f"00{i}":i for i in range(4)},matrix=matrix,index=index,
        persona_scores={key:{"alpha":i/10,"beta":1-i/10} for i,key in enumerate(items)},
        neighbors={"000":[{"neighbor_id":"001","similarity":0.8}]},
        centroids={"alpha":matrix[0],"beta":matrix[1]},version="test")


class CoreTests(unittest.TestCase):
    def test_profile_mixture_floor_override_zero_and_original_cold(self):
        c=fixture()
        r=RecommendRequest(user_id="u",persona_scores={"alpha":30,"beta":70,"unknown":100},
            session_interest={"top":9},price_weight=0)
        p=prepare(r,c.registry)
        self.assertEqual(p["ratios"],{"alpha":.3,"beta":.7})
        self.assertEqual(p["interest"],{"top":9,"pants":2.8})
        self.assertEqual(p["weights"]["price"],0)
        self.assertAlmostEqual(p["weights"]["personalization"],1.3)
        self.assertFalse(p["cold"])
        p=prepare(RecommendRequest(user_id="u",persona_hint="alpha"),c.registry)
        self.assertTrue(p["cold"]);self.assertEqual(p["interest"],{"top":8})
        p=prepare(RecommendRequest(user_id="u",persona_scores={"alpha":0,"beta":-1}),c.registry)
        self.assertTrue(all(v==1 for v in p["weights"].values()))

    def test_signals_exact_components_clicked_rejected_and_priority(self):
        c=fixture();r=RecommendRequest(user_id="u",recent_clicks=["000"],preferred_terms=["linen"],
            avoid_terms=["avoid"],session_interest={"shirt":2,"top":1},preferred_fit="regular")
        p=prepare(r,c.registry);rows=generate(c,r,p,persona_fit(c,p["ratios"]),DEFAULT_MODES)
        by={x["item_id"]:x for x in rows}
        self.assertNotIn("000",by);self.assertNotIn("005",by)
        x=by["001"];parts=x["candidate_components"]
        expected={"neighbors":6.4,"category_l2":3,"category_l1":2,"color":1,"brand":1.5,
                  "preferred":7,"avoid":-9,"interest_category_l2":8,"interest_category_l1":2,"fit":1,"fresh":.5}
        for k,v in expected.items():self.assertAlmostEqual(parts[k],v)
        self.assertEqual(x["candidate_reason"],"query_intent_match")
        self.assertEqual(rows[0]["item_id"],"001")
        self.assertTrue(all(x[k] for k in ("matches_recent_click_signal","matches_session_interest","matches_query_intent","matches_query_avoid")))
        self.assertTrue(any("embedding" in x["signals"] for x in rows))
        self.assertTrue(any("coverage" in x["signals"] for x in rows))
        self.assertIn("004",by)  # no vector, attribute/coverage candidate

    def test_gender_modes_unisex_and_color_off(self):
        c=fixture();r=RecommendRequest(user_id="u",recent_clicks=["000"],target_audience="men")
        p=prepare(r,c.registry);fits=persona_fit(c,{})
        filtered=generate(c,r,p,fits,DEFAULT_MODES)
        self.assertEqual({x["item_id"] for x in filtered},{"002","003"})
        for mode in ("soft","off"):
            rows=generate(c,r,p,fits,{**DEFAULT_MODES,"GENDER":mode,"COLOR_MAIN":"off"})
            self.assertEqual(len(rows),4)
            for x in rows:
                parts=x["candidate_components"]
                self.assertNotIn("color",parts)
                self.assertEqual(parts.get("gender",0),3 if mode=="soft" and c.items[x["item_id"]]["gender"] in ("men","unisex") else 0)

    def test_cold_fill_vector_and_coverage_singleton(self):
        c=fixture();r=RecommendRequest(user_id="u")
        p=prepare(r,c.registry);rows=generate(c,r,p,persona_fit(c,{}),DEFAULT_MODES)
        self.assertEqual(rows[0]["item_id"],"004")
        r=RecommendRequest(user_id="u",session_interest={"absent":1})
        p=prepare(r,c.registry);rows=generate(c,r,p,persona_fit(c,{}),DEFAULT_MODES)
        self.assertTrue(all("fill" in x["signals"] for x in rows))
        self.assertEqual(coverage_ids(c,[],"u",75),[])
        self.assertEqual(coverage_ids(c,["004"],"u",75),["004"])
        r=RecommendRequest(user_id="u",recent_clicks=["000","001"])
        expected=c.matrix[0]+.8*c.matrix[1];expected/=np.linalg.norm(expected)
        np.testing.assert_allclose(user_vector(c,r,{}),expected)
        np.testing.assert_allclose(user_vector(c,RecommendRequest(user_id="u"),{"beta":1}),c.matrix[1])

    def test_r3_formula_ties_zero_personalization_and_reason(self):
        c=fixture();r=RecommendRequest(user_id="u",preferred_terms=["linen"],avoid_terms=["avoid"],personalization_weight=0)
        p=prepare(r,c.registry);rows=[base_row("001",.9),base_row("002",.1)]
        rows[0].update(candidate_score=1,matches_query_intent=True);rows[1]["candidate_score"]=3
        result,fallback=rank(rows,c,r,p)
        self.assertFalse(fallback)
        self.assertEqual(result[0]["raw_score"],1)
        self.assertAlmostEqual(result[1]["raw_score"],-.04)
        self.assertEqual(result[1]["reason"],"query_intent_match")
        self.assertEqual(minmax([2,2]),[0,0]);self.assertEqual(minmax([]),[])

    def test_r4_near_score_and_diversity_guard(self):
        c=fixture();weights={k:1 for k in ("personalization","price","diversity","freshness","exploration")}
        rows=[{**base_row(k,0),"raw_score":score,"reason":"ranking_score"} for k,score in [("000",1),("001",1),("002",.5),("004",.4)]]
        main,enriched=rerank(rows,c,4,weights,0)
        self.assertEqual([x["item_id"] for x in main],["000","001","004","002"])
        self.assertEqual(enriched["001"]["rerank_components"]["diversity"],-.003)
        self.assertEqual(enriched["001"]["rerank_components"]["freshness"],.002)
        self.assertEqual(enriched["002"]["raw_score"],.5)

    def test_slots_ucb_reproducibility_zero_display_and_empty(self):
        self.assertEqual([exploration_slots(n,1) for n in (1,2,3,10,100)],[0,0,2,6,30])
        self.assertEqual(exploration_slots(20,0),0)
        snap=Snapshot({"a":{"reward":2,"impressions":4},"b":{"reward":0,"impressions":3}},total=2)
        self.assertAlmostEqual(ucb_values(snap,["a","b"])["a"],.5+.35*math.sqrt(math.log(8)/5))
        self.assertEqual(ucb_values(snap,["a","b"])["b"],0)
        c=fixture();r=RecommendRequest(user_id="u");p=prepare(r,c.registry)
        self.assertEqual(explore([],[],{},c,r,p,Snapshot({}),6),[])
        rows=[{**base_row("004",0),"raw_score":0,"reason":"ranking_score","is_exploration":False}]
        out=explore(rows,rows,{},c,r,p,Snapshot({}),6)
        self.assertEqual(out[0]["score"],0);self.assertEqual(out[0]["raw_score"],0)
        service=RecommendService(c,BanditStore())
        a=service.recommend(RecommendRequest(user_id="u",recent_clicks=["000"]))
        b=service.recommend(RecommendRequest(user_id="u",recent_clicks=["000"]))
        self.assertEqual(a["recommendations"],b["recommendations"])

    def test_redis_failure_once_and_reward_does_not_increment_impressions(self):
        client=MagicMock();pipe=client.pipeline.return_value
        pipe.execute.side_effect=redis.ConnectionError("unavailable")
        store=BanditStore(client,"test:")
        snap=store.snapshot([str(i) for i in range(150)])
        self.assertFalse(snap.available)
        self.assertFalse(store.record_impressions(["001"],"u",snap))
        self.assertEqual(client.pipeline.call_count,1)
        pipe.execute.side_effect=None
        client.reset_mock()
        store=BanditStore(client,"test:")
        self.assertTrue(store.record_reward("001","click"))
        pipe.hincrbyfloat.assert_called_with("test:bandit:item:001","reward",1.0)
        pipe.hincrby.assert_called_with("test:bandit:item:001","clicks",1)

    def test_rerank_only_subset_empty_single_and_search_score_zero(self):
        c=fixture();s=RecommendService(c,BanditStore())
        for candidates in ([],[{"item_id":"004","score":0}],[{"item_id":"001","score":.5},{"item_id":"005","score":10}]):
            result=s.recommend(RerankRequest(user_id="u",candidates=candidates),True)
            ids={r["item_id"] for r in result["recommendations"]}
            self.assertTrue(ids<={r["item_id"] for r in candidates}-{"005"})
            self.assertEqual(result["trace"][1]["source"],"skipped")
            if ids=={"004"}:
                self.assertEqual(result["recommendations"][0]["candidate_score"],0)

    def test_nonzero_snapshot_reproducibility_and_exploration_formula(self):
        c=fixture();request=RecommendRequest(user_id="u",top_n=3,recent_clicks=["000"])
        profile=prepare(request,c.registry)
        snapshot=Snapshot({"002":{"reward":2,"impressions":4}},total=20)
        class FrozenStore:
            def snapshot(self,ids):return snapshot
            def record_impressions(self,ids,user_id,state):return True
        service=RecommendService(c,FrozenStore())
        a=service.recommend(request)["recommendations"]
        b=service.recommend(request)["recommendations"]
        self.assertEqual(a,b)
        for row in a:
            if row["is_exploration"]:
                self.assertAlmostEqual(row["exploration_score"],sum(row["exploration_components"].values()))
        one=RecommendRequest(user_id="u",session_interest={"a":1,"b":2})
        two=RecommendRequest(user_id="u",session_interest={"b":2,"a":1})
        self.assertEqual(seed_for(one,prepare(one,c.registry)),seed_for(two,prepare(two,c.registry)))

    def test_dns_like_stall_has_batch_deadline_and_no_queued_retries(self):
        release=Event();client=MagicMock();pipe=client.pipeline.return_value
        def blocked():
            release.wait(2)
            raise redis.ConnectionError("dns_failure")
        pipe.execute.side_effect=blocked
        store=BanditStore(client)
        try:
            start=perf_counter();snapshot=store.snapshot(["001"])
            self.assertLess(perf_counter()-start,.5)
            self.assertFalse(snapshot.available)
            start=perf_counter()
            for _ in range(10):self.assertFalse(store.snapshot(["001"]).available)
            self.assertLess(perf_counter()-start,.1)
            self.assertEqual(pipe.execute.call_count,1)
            # Only the owning worker resets the live pipeline after completion.
        finally:
            release.set();store._executor.shutdown(wait=True)

    def test_r4_adjusts_only_near_scores_and_coverage_category_cap(self):
        c=fixture();weights={k:1 for k in ("personalization","price","diversity","freshness","exploration")}
        weights["freshness"]=5
        rows=[{**base_row(k,0),"raw_score":score,"reason":"ranking_score"} for k,score in [("000",1),("001",1),("004",.5)]]
        main,_=rerank(rows,c,3,weights,0)
        self.assertEqual(main[0]["item_id"],"001")
        self.assertEqual(main[-1]["item_id"],"004")
        for i in range(50):c.items[f"extra{i}"]={"category_l2":"one"}
        found=coverage_ids(c,[f"extra{i}" for i in range(50)],"u",75)
        self.assertEqual(len(found),20)

    def test_r5_exact_components_and_inserted_exploration(self):
        c=fixture();request=RecommendRequest(user_id="u",top_n=3)
        profile=prepare(request,c.registry)
        main=[{**base_row("000",0),"raw_score":1,"reason":"ranking_score","is_exploration":False}]
        first={**base_row("002",0),"raw_score":0,"candidate_reason":"coverage_exploration"}
        second={**base_row("004",0),"raw_score":1}
        c.items["004"]["is_new_item"]=True
        snapshot=Snapshot({"004":{"reward":1,"impressions":1}},10)
        rows=explore(main+[first,second],main,{},c,request,profile,snapshot,2)
        self.assertEqual(rows[0]["item_id"],"000")
        by={r["item_id"]:r for r in rows}
        a=by["002"]["exploration_components"];b=by["004"]["exploration_components"]
        self.assertEqual(a["diversity"],-.2);self.assertEqual(a["coverage"],2)
        self.assertEqual(b["score"],.25);self.assertEqual(b["ucb"],.6);self.assertEqual(b["freshness"],.3)
        self.assertEqual(sum(r["is_exploration"] for r in rows),2)
