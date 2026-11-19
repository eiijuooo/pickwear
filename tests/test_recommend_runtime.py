import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from common.schema import RecommendRequest
from rec_models.catalog import RecCatalog
from rec_models.app import create_app
from rec_models.bandit_store import BanditStore
from rec_models.profile import prepare,persona_fit
from rec_models.candidate_service import eligible,coverage_ids,eligible_vector_neighbors
from search_engine.retrieval import vector_candidates
from rec_models.recommend_service import RecommendService
from search_engine.config import DEFAULT_MODES

ROOT=Path(__file__).resolve().parents[1]


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sqlite3,"connect",side_effect=AssertionError("source_db_forbidden")):
            cls.catalog=RecCatalog(ROOT/"data",ROOT/"persona/persona_registry.json")
        cls.service=RecommendService(cls.catalog,BanditStore())

    def test_counts_missing_vectors_all_eligible_and_cold_attribute_coverage(self):
        c=self.catalog;r=RecommendRequest(user_id="u")
        self.assertEqual(c.counts,{"all_items":10410,"service_items":10246,"index_items":10229,"service_without_embedding":17})
        missing=set(c.items)-set(c.ids)
        self.assertEqual(len(missing),17)
        allowed=eligible(c,r,DEFAULT_MODES)
        self.assertTrue(missing<=allowed)
        for key in missing:
            self.assertEqual(coverage_ids(c,[key],"u",1),[key])
            self.assertIn(key,c.lookup["category_l2"][c.items[key]["category_l2"]])
            self.assertIn(key,c.persona_scores)

    def test_all_personas_differ_and_click_changes_results(self):
        top={}
        for key in self.catalog.registry:
            result=self.service.recommend(RecommendRequest(user_id="audit",top_n=20,persona_hint=key))
            top[key]=[r["item_id"] for r in result["recommendations"]]
            self.assertEqual(len(top[key]),20)
        self.assertEqual(len({tuple(v) for v in top.values()}),len(top))
        first=next(iter(top.values()))[0]
        result=self.service.recommend(RecommendRequest(user_id="audit",top_n=20,recent_clicks=[first]))
        ids=[r["item_id"] for r in result["recommendations"]]
        self.assertNotIn(first,ids)
        self.assertNotEqual(ids,next(iter(top.values())))

    def test_http_metadata_validation_and_redis_fallback(self):
        with TestClient(create_app(self.service)) as client:
            for route in ("/recommend","/rerank-candidates"):
                body={"user_id":"u"}
                if route.endswith("candidates"):body["candidates"]=[]
                response=client.post(route,json=body)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json()["degraded"],["redis"])
                self.assertTrue({"request_id","catalog_version","trace"}<=response.json().keys())
            for payload in ({},{"user_id":"u","top_n":True},{"user_id":"u","top_n":101},
                            {"user_id":"u","price_weight":-1},{"user_id":"u","recent_clicks":[1]}):
                result=client.post("/recommend",json=payload)
                self.assertEqual(result.status_code,422)
                self.assertTrue({"request_id","catalog_version","trace"}<=result.json().keys())
            for response in (client.get("/missing"),client.get("/recommend"),client.post("/recommend",content="{")):
                self.assertGreaterEqual(response.status_code,400)
                self.assertTrue({"request_id","catalog_version","trace"}<=response.json().keys())
            self.assertEqual(client.get("/health").json()["catalog_version"],self.catalog.version)

    def test_bounded_vector_fetch_matches_full_eligible_search(self):
        c=self.catalog
        for audience in ("all","men","women"):
            r=RecommendRequest(user_id="u",target_audience=audience,recent_clicks=c.ids[:3])
            allowed=eligible(c,r,DEFAULT_MODES)
            vector=c.matrix[0]
            full=[x for x in vector_candidates(c,vector,len(c.ids)) if x["item_id"] in allowed][:37]
            bounded=eligible_vector_neighbors(c,vector,allowed,37)
            self.assertEqual([x["item_id"] for x in bounded],[x["item_id"] for x in full])
