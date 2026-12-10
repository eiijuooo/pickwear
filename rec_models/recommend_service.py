"""Measured R1-R5 orchestration. Redis failure never removes recommendation results."""
from common.pipeline import Pipeline
from rec_models.profile import prepare, persona_fit
from rec_models.candidate_service import generate, eligible, base_row
from rec_models.ranking_service import rank
from rec_models.rerank_bridge import rerank, explore, exploration_slots, DEFAULT_EXPLORATION_RATIO
from search_engine.config import DEFAULT_MODES
from rec_models.bandit_store import Snapshot
from collections import OrderedDict
from threading import Lock

SEARCH_SCORE_FLOOR = 0.01
FIT_CACHE_SIZE=32


class RecommendService:
    def __init__(self,catalog,bandit,modes=None,exploration_ratio=DEFAULT_EXPLORATION_RATIO):
        self.catalog, self.bandit = catalog, bandit
        self.modes = dict(modes or DEFAULT_MODES)
        self.exploration_ratio = exploration_ratio
        self._fits=OrderedDict();self._fits_lock=Lock()

    def recommend(self,request,rerank_only=False,redis_available=True,snapshot_override=None):
        if request.preference_mode == 'style_v2':
            from rec_models.style_service import recommend_style
            return recommend_style(self,request,rerank_only)
        pipe = Pipeline()
        fit_info={}
        def apply():
            profile = prepare(request,self.catalog.registry)
            if rerank_only:
                keys={c.item_id for c in request.candidates if c.item_id in self.catalog.items}
                fits=persona_fit(self.catalog,profile['ratios'],keys)
                fit_info.update(persona_fit_cache='not_used',fits_evaluated=len(keys))
            else:
                key=tuple(profile['ratios'].items()) # preserve floating-point summation order
                with self._fits_lock:
                    fits=self._fits.get(key)
                    if fits is not None:self._fits.move_to_end(key)
                fit_info.update(persona_fit_cache='hit' if fits is not None else 'miss',fits_evaluated=0 if fits is not None else len(self.catalog.items))
                if fits is None:
                    fits=persona_fit(self.catalog,profile['ratios'])
                    with self._fits_lock:
                        self._fits[key]=fits
                        while len(self._fits)>FIT_CACHE_SIZE:self._fits.popitem(last=False)
            return profile,fits
        profile,fits = pipe.step("R1","페르소나 반영",len(request.persona_scores),"rule",apply,
                                  lambda p:len(p[0]["ratios"]))
        pipe.trace[-1].update(cold_start=profile["cold"], applied_weights=profile["weights"])
        if request.freshness_weight is not None:
            pipe.trace[-1]['ignored_fields']=['freshness_weight']
        pipe.trace[-1].update(fit_info)
        if rerank_only:
            allowed,seen,rows = eligible(self.catalog,request,self.modes,'search'),set(),[]
            for i,candidate in enumerate(request.candidates,1):
                key = candidate.item_id
                if key not in allowed or key in seen:
                    continue
                seen.add(key)
                row = base_row(key,fits[key])
                row.update(candidate_score=candidate.score if candidate.score is not None else max(SEARCH_SCORE_FLOOR,1/i),
                           candidate_reason="search_candidate")
                row["candidate_components"] = {"search":row["candidate_score"]}
                text = self.catalog.items[key]["search_text"]
                row["matches_query_intent"] = any(t.casefold() in text for t in request.preferred_terms if t.strip())
                row["matches_query_avoid"] = any(t.casefold() in text for t in request.avoid_terms if t.strip())
                rows.append(row)
            pipe.skip("R2","후보 생성",len(rows),"input_candidates_only")
        else:
            rows = pipe.step("R2","후보 생성",len(self.catalog.items),"rule",
                lambda:generate(self.catalog,request,profile,fits,self.modes),len)
        ranked,fallback = pipe.step("R3","규칙 랭킹",len(rows),"rule",
            lambda:rank(rows,self.catalog,request,profile),lambda v:len(v[0]))
        if fallback:
            pipe.trace[-1].update(source="fallback",status="fallback",note="candidate_minmax_only")
        slots = exploration_slots(request.top_n,profile["weights"]["exploration"],self.exploration_ratio)
        main,enriched = pipe.step("R4","리랭크",len(ranked),"rule",
            lambda:rerank(ranked,self.catalog,request.top_n,profile["weights"],slots),lambda v:len(v[0]),exploration_slots=slots)
        def final():
            snapshot = snapshot_override if snapshot_override is not None else (self.bandit.snapshot([r["item_id"] for r in ranked]) if redis_available else Snapshot({},available=False))
            result = explore(ranked,main,enriched,self.catalog,request,profile,snapshot,slots)
            recorded = (self.bandit.record_impressions([r["item_id"] for r in result],request.user_id,snapshot) if redis_available else False) if request.record_impressions else True
            return result,snapshot.available,recorded
        result,available,recorded = pipe.step("R5","탐색 슬롯·노출",len(ranked),"rule",final,lambda v:len(v[0]))
        pipe.trace[-1].update(redis_snapshot="available" if available else "unavailable",
            impressions_recorded=recorded if request.record_impressions else False,
            impressions_owner="rec-models" if request.record_impressions else "gateway",
            exploration_selected=sum(r["is_exploration"] for r in result))
        pipe.trace[-1]['upstream_redis_unavailable']=not redis_available
        if not available or not recorded:
            pipe.trace[-1].update(status="fallback",note="redis_unavailable_statistics_skipped")
        output = []
        for row in result:
            item = self.catalog.items[row["item_id"]]
            fields = {k:v for k,v in item.items() if k not in ("search_text","source_image_url")}
            output.append({**fields,**row,"product_id":row["item_id"],"category":item["category_l2"],
                           "main_category":item["category_l1"],"slot":"bottom" if item["category_l1"]=="pants" else item["category_l1"],
                           "image_url":f"/api/images/{row['item_id']}?size=thumb"})
        return {"recommendations":output,"user_id":request.user_id,"applied_weights":profile["weights"],
                "persona":max(profile["ratios"],key=profile["ratios"].get) if profile["ratios"] else None,
                "persona_scores":profile["ratios"],"session_interest":profile["interest"],"cold_start":profile["cold"],
                "model_type":"rule","trace":pipe.trace,"degraded":[] if available and recorded else ["redis"]}
