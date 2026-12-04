import base64
import io
import json
from pathlib import Path
import shutil
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient
from common.catalog import Catalog
from common import ai_gateway
from search_engine.app import create_app
from search_engine.engine import SearchEngine
from search_engine.query_parser import parse_details
from search_engine.retrieval import vector_candidates, cross_similarity, keyword_candidates
from search_engine.config import DEFAULT_MODES

ROOT = Path(__file__).resolve().parents[1]


def encoded_image(fmt="JPEG"):
    stream = io.BytesIO()
    Image.new("RGB", (20, 20)).save(stream, format=fmt)
    return base64.b64encode(stream.getvalue()).decode()


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(ROOT / "data")
        cls.engine = SearchEngine(cls.catalog)

    def test_published_counts_and_missing_vectors_are_keyword_candidates(self):
        self.assertEqual(self.catalog.counts, {"all_items":10410, "service_items":10246,
                                             "index_items":10229, "service_without_embedding":17})
        missing = [key for key in self.catalog.items if key not in self.catalog.positions]
        for key in missing:
            row = self.catalog.items[key]
            parsed, spans = parse_details(row["name"][:200])
            candidates = keyword_candidates(self.catalog, parsed, spans, DEFAULT_MODES, len(self.catalog.items))
            self.assertIn(key, {r["item_id"] for r in candidates})

    def test_vector_top150_matches_independent_numpy(self):
        for i in np.linspace(0, len(self.catalog.ids)-1, 12, dtype=int):
            vector = self.catalog.matrix[i]
            result = vector_candidates(self.catalog, vector)
            expected = self.catalog.matrix @ vector
            self.assertEqual(len(result), 150)
            for row in result:
                self.assertAlmostEqual(row["vector_score"], float(expected[self.catalog.positions[row["item_id"]]]), places=5)
            self.assertGreaterEqual(min(r["vector_score"] for r in result), np.partition(expected, -150)[-150]-1e-5)

    def test_cross_valid_unknown_missing_and_duplicate_ids(self):
        a,b = self.catalog.ids[:2]
        missing = next(key for key in self.catalog.items if key not in self.catalog.positions)
        result = cross_similarity(self.catalog, [a,b,a,missing,"unknown"])
        self.assertEqual(len(result["similarities"]), 2)
        self.assertAlmostEqual(result["similarities"][a][b], float(self.catalog.matrix[0] @ self.catalog.matrix[1]), places=6)
        self.assertEqual(result["unavailable"], {missing:"embedding_missing", "unknown":"unknown_or_rejected_id"})

    def test_runtime_without_raw_and_no_sqlite_calls(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as temp:
            runtime = Path(temp)
            source = ROOT / "data/index"
            version = self.catalog.version
            (runtime / "index" / version).mkdir(parents=True)
            shutil.copyfile(source / "current", runtime / "index/current")
            for name in ("manifest.json", "items.parquet", "item_ids.json", "item_embeddings.npy", "faiss.index"):
                shutil.copyfile(source / version / name, runtime / "index" / version / name)
            with patch.object(sqlite3, "connect", side_effect=AssertionError("runtime_sqlite_forbidden")):
                catalog = Catalog(runtime)
                response = SearchEngine(catalog).search({"query":"검정 와이드 슬랙스"})
            self.assertFalse((runtime / "raw").exists())
            self.assertEqual(response["search_mode"], "keyword")
            self.assertTrue(response["results"])

    def test_api_metadata_validation_fallback_and_no_outbound(self):
        with TestClient(create_app(self.engine)) as client, \
                patch.object(socket.socket, "connect", side_effect=AssertionError("outbound_forbidden")):
            good = client.post("/search", json={"query":"검정 와이드 슬랙스"})
            self.assertEqual(good.status_code, 200)
            body = good.json()
            self.assertEqual(body["parsed_query"]["residual"], "와이드")
            self.assertEqual(body["search_mode"], "keyword")
            self.assertEqual([t["stage"] for t in body["trace"]], ["Q1","Q2","Q4","Q3","Q5","Q6","Q7"])
            self.assertTrue(all(t["source"] != "llm" for t in body["trace"]))
            self.assertTrue(body["results"][0]["image_url"].startswith("/api/images/"))
            cases = [({},422), ({"query":"x"*201},422), ({"query":"x","top_k":0},422),
                     ({"query":"x","top_k":201},422), ({"query":"x","top_k":True},422),
                     ({"query":"x","vector":[0]*768},422), ({"image_base64":"bad"},422),
                     ({"image_base64":encoded_image("GIF")},422),
                     ({"image_base64":encoded_image()},503),
                     ({"query":"슬랙스","image_base64":encoded_image()},200),
                     ({"image_base64":"A"*(7*1024*1024)},422)]
            for payload,status in cases:
                response = client.post("/search",json=payload)
                self.assertEqual(response.status_code,status)
                self.assertTrue({"request_id","catalog_version","trace"} <= response.json().keys())
            for response in (client.get("/missing"), client.get("/search"),
                             client.post("/search",content="{bad",headers={"Content-Type":"application/json"}),
                             client.post("/cross-similarity",json={"item_ids":[123]})):
                self.assertGreaterEqual(response.status_code,400)
                self.assertTrue({"request_id","catalog_version","trace"} <= response.json().keys())
            self.assertEqual(client.get("/health").json()["external_ai_calls"],0)

    def test_injected_vector_path_and_embedding_failure(self):
        catalog = self.catalog
        class StoredVector:
            embedding_source = "index"
            def embed_text(self, text):
                return catalog.matrix[0]
            def complete_json(self, prompt, schema):
                raise ai_gateway.AIUnavailable()
        engine = SearchEngine(catalog, ai=StoredVector(), ai_disabled=False)
        result = engine.search({"query":"검정 슬랙스"})
        self.assertEqual(result["search_mode"], "hybrid")
        self.assertEqual(len({r["item_id"] for r in result["results"]}),len(result["results"]))
        with patch.object(engine.ai,"embed_text",side_effect=ai_gateway.AIUnavailable()):
            self.assertEqual(engine.search({"query":"검정 슬랙스"})["search_mode"],"keyword")

    def test_gateway_is_explicit_failure_even_when_flag_enabled(self):
        with patch.dict("os.environ", {"AI_DISABLED":"0"}):
            with self.assertRaisesRegex(ai_gateway.AIUnavailable,"ai_not_allowed"):
                ai_gateway.embed_text("query")
