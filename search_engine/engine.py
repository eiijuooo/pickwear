"""Q1-Q7 orchestration, without personalization or gateway routes."""
import json
from pathlib import Path
import numpy as np
from pydantic import ValidationError
from common import ai_gateway
from common.ai_policy import CURRENT
from common.pipeline import Pipeline
from common.search_terms import L2_PARENT, COLOR_QUERY_TERMS, FIT_TERMS
from search_engine.config import DEFAULT_MODES
from search_engine.query_parser import parse_details
from search_engine.validation import validate_request
from search_engine.retrieval import (keyword_candidates, vector_candidates, merge_candidates,
                                      normalize_query, KEYWORD_MERGE_LIMIT)
from search_engine.filters import rank_candidates

MIN_RESIDUAL_WORDS = 2
PROMPT_DIR = Path(__file__).resolve().parents[1] / "common/prompts"
AI_FAILURES = (ai_gateway.AIUnavailable, ai_gateway.AIInvalidOutput, ValueError, TimeoutError, OSError)
ALLOWED_Q3 = {"categories_l2": set(L2_PARENT), "colors": set(COLOR_QUERY_TERMS),
              "season": {"spring", "summer", "fall", "winter"}, "fit": set(FIT_TERMS),
              "preferred_terms": set(L2_PARENT), "avoid_terms": set(L2_PARENT)}


class SearchFailure(Exception):
    def __init__(self, status, reason, trace):
        self.status, self.reason, self.trace = status, reason, trace


def merge_ai(parsed, value):
    if not isinstance(value, dict):
        raise ai_gateway.AIInvalidOutput("expected_object")
    merged = {**parsed, "sources": dict(parsed["sources"])}
    for key, allowed in ALLOWED_Q3.items():
        if merged.get(key):
            continue
        candidate = value.get(key)
        if key == "fit":
            accepted = candidate if isinstance(candidate, str) and candidate in allowed else None
        else:
            accepted = list(dict.fromkeys(v for v in candidate if isinstance(v, str) and v in allowed)) if isinstance(candidate, list) else []
        if accepted:
            merged[key] = accepted
            merged["sources"][key] = "llm"
    return merged


class SearchEngine:
    def __init__(self, catalog, modes=None, ai=ai_gateway, ai_disabled=True, intent_cache=None):
        self.catalog, self.modes = catalog, dict(modes or DEFAULT_MODES)
        self.ai, self.ai_disabled = ai, ai_disabled
        self.intent_cache=intent_cache

    def search(self, payload):
        pipeline = Pipeline()
        try:
            request, image = pipeline.step("Q1", "입력 검증", 1, "rule", lambda: validate_request(payload))
        except (ValueError, ValidationError) as error:
            # Do not echo validation input (it can contain image bytes or sensitive text).
            reason = "invalid_request" if isinstance(error, ValidationError) else str(error)
            raise SearchFailure(422, reason, pipeline.trace) from None
        if request.query.strip():
            if self.intent_cache:
                (parsed,spans),cache_info=pipeline.step("Q2","규칙 파서",1,"rule",lambda:self.intent_cache.parse(request.query))
                pipeline.trace[-1].update(cache_info)
            else:parsed, spans = pipeline.step("Q2", "규칙 파서", 1, "rule", lambda: parse_details(request.query))
        else:
            parsed, spans = parse_details("")
            pipeline.skip("Q2", "규칙 파서", 0, "image_only")
        def embed():
            if self.ai_disabled:
                return None, "ai_disabled"
            if not self.catalog.ids:
                return None, "empty_vector_index"
            try:
                vectors = []
                if request.query.strip():
                    vectors.append(normalize_query(self.ai.embed_text(request.query)))
                if image is not None:
                    vectors.append(normalize_query(self.ai.embed_image(image)))
                return normalize_query(np.mean(vectors, axis=0)), None
            except AI_FAILURES:
                return None, "embedding_unavailable"
        vector, reason = pipeline.step("Q4", "벡터화", int(bool(request.query.strip())) + int(image is not None),
                                       "fallback", embed, lambda pair: int(pair[0] is not None))
        if vector is None or not self.catalog.ids:
            pipeline.trace[-1].update(source="fallback", status="fallback", note=reason or "empty_vector_index")
            mode = "keyword"
        else:
            pipeline.trace[-1]["source"] = getattr(self.ai, "embedding_source", "llm")
            active=CURRENT.get()
            if active and active.records and all(r["status"]=="cache" for r in active.records):
                pipeline.trace[-1]["source"]="cache"
            mode = "vector"
        policy = CURRENT.get()
        exhausted = bool(policy and ("A4" not in policy.allowed or sum(r["provider_calls"] for r in policy.records) >= policy.max_calls or policy.remaining() <= 0))
        if len(parsed["residual"].split()) < MIN_RESIDUAL_WORDS or self.ai_disabled or exhausted:
            pipeline.skip("Q3", "보조 해석", 1, "ai_disabled" if self.ai_disabled else "ai_budget_exhausted" if exhausted else "insufficient_residual")
        else:
            def interpret():
                try:
                    prompt = (PROMPT_DIR / "search_parse.txt").read_text(encoding="utf-8")
                    prompt += "\n" + json.dumps({"residual": parsed["residual"]}, ensure_ascii=False)
                    schema = json.loads((PROMPT_DIR / "search_parse.schema.json").read_text(encoding="utf-8"))
                    value = self.ai.complete_json(prompt, schema)
                    return merge_ai(parsed, value), None
                except AI_FAILURES:
                    return parsed, "ai_interpretation_unavailable"
            parsed, reason = pipeline.step("Q3", "보조 해석", 1, "rule", interpret)
            pipeline.trace[-1].update(source="llm" if not reason and "llm" in parsed["sources"].values() else "rule",
                                      status="fallback" if reason else "executed", note=reason)
            if policy and policy.records and policy.records[-1]["point"]=="A4" and policy.records[-1]["status"]=="cache":
                pipeline.trace[-1]["source"]="cache"
        if mode == "keyword" and not request.query.strip():
            for stage, name in (("Q5", "검색"), ("Q6", "조건 필터"), ("Q7", "결합")):
                pipeline.skip(stage, name, 0, "image_embedding_unavailable")
            raise SearchFailure(503, "image_embedding_unavailable", pipeline.trace)
        merge = mode == "vector" and bool(parsed["categories_l2"] or parsed["category_l1"] or parsed["colors"])
        def retrieve():
            if mode == "keyword":
                return keyword_candidates(self.catalog, parsed, spans, self.modes)
            found = vector_candidates(self.catalog, vector)
            return merge_candidates(found, keyword_candidates(self.catalog, parsed, spans, self.modes, KEYWORD_MERGE_LIMIT)) if merge else found
        candidates = pipeline.step("Q5", "후보 검색", len(self.catalog.items) if mode == "keyword" else len(self.catalog.ids),
                                   "fallback" if mode == "keyword" else "index", retrieve, len,
                                   search_mode="hybrid" if merge else mode, keyword_merge_limit=KEYWORD_MERGE_LIMIT if merge else 0)
        ranked, details = pipeline.step("Q6", "조건 필터·정렬", len(candidates), "rule",
            lambda: rank_candidates(candidates, self.catalog, parsed, self.modes, request.top_k, mode, request.target_audience),
            lambda value: len(value[0]))
        pipeline.trace[-1].update(details)
        def join():
            results = []
            for candidate in ranked:
                item = self.catalog.items[candidate["item_id"]]
                public = {key: value for key,value in item.items() if key not in ("source_image_url", "search_text")}
                results.append({**public, **candidate, "image_url": f"/api/images/{item['item_id']}?size=thumb"})
            return results
        results = pipeline.step("Q7", "상품 결합", len(ranked), "store", join, len)
        return {"catalog_version": self.catalog.version, "parsed_query": parsed, "results": results,
                "search_mode": "hybrid" if merge else mode, "trace": pipeline.trace,
                "degraded": (["ai_embedding"] if mode == "keyword" else [])+(["ai_interpretation"] if any(t['stage']=='Q3' and t.get('status')=='fallback' for t in pipeline.trace) else [])+(["redis"] if any(t.get("note")=="redis_unavailable" for t in pipeline.trace) else []),
                "ai": {"records": list(policy.records) if policy else [], "provider_calls": sum(r["provider_calls"] for r in policy.records) if policy else 0}}
