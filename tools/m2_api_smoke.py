"""Actual loopback HTTP acceptance run; never calls a collection/publishing task."""
import base64
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
from time import perf_counter
import urllib.request
import urllib.error
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common.catalog import Catalog

BASE = "http://127.0.0.1:8002"
WARMUP = 5
SAMPLES = 100
QUERIES = ["검정 와이드 슬랙스", "츄리닝 팬츠", "여성 여름 셔츠 5만원 이하", "데이트 니트", "흰색 티셔츠"]


def call(path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    start = perf_counter()
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        result = json.load(response)
        status = response.status
    assert {"request_id", "catalog_version", "trace"} <= result.keys()
    return status, result, (perf_counter()-start)*1000


def main():
    catalog = Catalog(ROOT / "data")
    status, health, _ = call("/health")
    assert status == 200 and health["ai_disabled"] and health["external_ai_calls"] == 0
    assert health["catalog_version"] == catalog.version
    examples = []
    for query in QUERIES:
        status, body, elapsed = call("/search", {"query": query})
        assert status == 200 and body["search_mode"] == "keyword" and body["results"]
        assert [t["stage"] for t in body["trace"]] == ["Q1","Q2","Q4","Q3","Q5","Q6","Q7"]
        assert all(t["source"] != "llm" for t in body["trace"])
        examples.append({"query": query, "parsed_query": body["parsed_query"], "trace": body["trace"],
                         "top3": [{k: r[k] for k in ("item_id", "name", "price", "score", "image_url")}
                                  for r in body["results"][:3]], "ms": elapsed})
    first = examples[0]["parsed_query"]
    assert first["colors"] == ["black"] and first["categories_l2"] == ["슬랙스"]
    assert first["residual"] == "와이드" and first["fit"] is None
    stream = io.BytesIO()
    Image.new("RGB", (20, 20)).save(stream, "JPEG")
    failures = []
    for body, expected in [({}, 422), ({"query": "x", "vector": [0]*768}, 422),
                           ({"image_base64": base64.b64encode(stream.getvalue()).decode()}, 503),
                           ({"query": "x", "top_k": 201}, 422)]:
        status, result, _ = call("/search", body)
        assert status == expected
        failures.append({"status": status, "error": result["error"], "trace": result["trace"]})
    missing = [key for key in catalog.items if key not in catalog.positions]
    missing_found = []
    for key in missing:
        status, result, _ = call("/search", {"query": catalog.items[key]["name"][:200], "top_k": 150})
        assert status == 200 and key in {r["item_id"] for r in result["results"]}
        missing_found.append(key)
    a, b = catalog.ids[:2]
    status, cross, _ = call("/cross-similarity", {"item_ids": [a, b, missing[0], "unknown"]})
    assert status == 200
    assert abs(cross["similarities"][a][b] - float(catalog.matrix[0] @ catalog.matrix[1])) < 1e-5
    assert cross["unavailable"][missing[0]] == "embedding_missing"
    durations = []
    for i in range(WARMUP + SAMPLES):
        status, _, elapsed = call("/search", {"query": QUERIES[i % len(QUERIES)]})
        assert status == 200
        if i >= WARMUP:
            durations.append(elapsed)
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "health": health,
              "examples": examples, "errors": failures, "missing_vector_items_found": missing_found,
              "cross_similarity": cross, "passed": True,
              "latency": {"conditions": "Windows host -> Linux Docker 8002 loopback, sequential HTTP, AI_DISABLED=1, top_k=10, five queries",
                          "warmup": WARMUP, "samples": SAMPLES, "p50_ms": float(np.percentile(durations, 50)),
                          "p95_ms": float(np.percentile(durations, 95)), "max_ms": max(durations)},
              "ai_calls_evidence": "No SDK or external transport in gateway; AI_DISABLED bypass; unit tests forbid socket.connect during requests. Production call metering deferred to M4."}
    (ROOT / "evaluation/reports/m2_api_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": True, "version": catalog.version, "missing_found": len(missing_found), "latency": report["latency"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
