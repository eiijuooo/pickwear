"""Q1-Q7 orchestration, without personalization or gateway routes."""
import time
from pydantic import ValidationError
from common import ai_gateway
from common.ai_policy import CURRENT
from common.ai_limits import public_limits
from common.pipeline import Pipeline
from search_engine.config import DEFAULT_MODES
from search_engine.query_parser import parse_details
from search_engine.query_guidance import build as customer_guidance
from search_engine.validation import validate_request
from search_engine.retrieval import (keyword_candidates, vector_candidates, merge_candidates,
                                      normalize_query, KEYWORD_MERGE_LIMIT)
from search_engine.filters import rank_candidates
from search_engine import parallel_ai
from search_engine.embedding_inputs import collect
from search_engine.intent import interpret as interpret_intent, merge_ai
from search_engine import photo_color, photo_foreground, photo_attributes

MIN_RESIDUAL_WORDS = 2
AI_FAILURES = (ai_gateway.AIUnavailable, ai_gateway.AIInvalidOutput, ValueError, TimeoutError, OSError)


class SearchFailure(Exception):
    def __init__(self, status, reason, trace):
        self.status, self.reason, self.trace = status, reason, trace


class SearchEngine:
    def __init__(self, catalog, modes=None, ai=ai_gateway, ai_disabled=True, intent_cache=None):
        self.catalog, self.modes = catalog, dict(modes or DEFAULT_MODES)
        self.ai, self.ai_disabled = ai, ai_disabled
        self.intent_cache=intent_cache
        self.photo_color_config = photo_color.settings() if photo_color.enabled() else None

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
        policy = CURRENT.get()
        eligible_intent = len(parsed['residual'].split()) >= MIN_RESIDUAL_WORDS and not self.ai_disabled
        def intent():
            local_pipe = Pipeline();started_at=time.time()
            remaining_at_start = policy.remaining() if policy else None
            metadata = {'added_conditions': {}, 'unresolved': [parsed['residual']] if parsed['residual'] else []}
            def interpret():
                try:
                    value, details = interpret_intent(parsed, self.ai)
                    metadata.update(details)
                    return value, None
                except AI_FAILURES:return parsed, 'ai_interpretation_unavailable'
            value, failure = local_pipe.step('Q3', '보조 해석', 1, 'rule', interpret)
            row=local_pipe.trace[-1]
            row.update(source='llm' if not failure and 'llm' in value['sources'].values() else 'rule',
                       status='fallback' if failure else 'executed',note=failure,
                       started_at=started_at,finished_at=time.time(),
                       remaining_at_start_seconds=remaining_at_start, **metadata)
            records=[r for r in policy.records if r['point']=='A4'] if policy else []
            if records and records[-1]['status']=='cache':row['source']='cache'
            if records:
                record=records[-1]
                row.update(provider_attempted=bool(record['provider_calls']),
                    ai_status=record['status'], failure_reason=record.get('reason') or record.get('failure_category'),
                    output_validation_ms=record.get('validation_ms'))
                if record.get('limit_scope'):row.update(public_limits(records,'generate') or {})
            return value,row
        future = None
        input_count = int(bool(request.query.strip())) + int(image is not None)
        if (policy and request.query.strip() and eligible_intent
                and 'A4' in policy.allowed and policy.max_calls >= input_count + 1):
            future=parallel_ai.start(policy,intent)
        vector_started=time.time()
        photo_observation = None
        def vectorize():
            nonlocal photo_observation
            if self.photo_color_config and image is not None and not self.photo_color_config.get('semantic'):
                photo_observation = photo_foreground.analyze(image, self.photo_color_config)
            return collect(self.ai, request.query, image, policy,
                           self.ai_disabled, bool(self.catalog.ids))
        vector, reason, used, failures = pipeline.step("Q4", "벡터화", input_count,
            "fallback", vectorize,
            lambda outcome: int(outcome[0] is not None))
        input_types = (['text'] if request.query.strip() else []) + (['image'] if image is not None else [])
        pipeline.trace[-1].update(input_types=input_types, vector_inputs=used,
                                 input_failures=failures, input_limits={k:info for k in input_types
                                     if (info:=public_limits(policy.records if policy else [],'embed_'+k))})
        if photo_observation:
            pipeline.trace[-1]['photo_observation'] = photo_observation
        if vector is None or not self.catalog.ids:
            pipeline.trace[-1].update(source="fallback", status="fallback", note=reason or "empty_vector_index")
            pipeline.trace[-1]['failure_reason'] = reason or 'empty_vector_index'
            mode = "keyword"
        else:
            pipeline.trace[-1]["source"] = getattr(self.ai, "embedding_source", "llm")
            active=CURRENT.get()
            used_records = [r for r in active.records if r['point']=='A3' and r.get('kind') in {'embed_'+k for k in used}] if active else []
            if used_records and all(r['status']=='cache' for r in used_records):
                pipeline.trace[-1]["source"]="cache"
            mode = "vector"
            if failures:
                pipeline.trace[-1].update(status='fallback', note='partial_embedding',
                                         failure_reason='partial_embedding')
        if future is not None:
            pipeline.trace[-1].update(parallel_group='search_ai',started_at=vector_started,finished_at=time.time())
            outcome=parallel_ai.finish(future,policy)
            if outcome is None:
                pipeline.skip('Q3','보조 해석',1,'deadline_exhausted')
                pipeline.trace[-1].update(source='fallback',status='fallback',
                    unresolved=[parsed['residual']], added_conditions={})
            else:
                parsed,row=outcome;row['parallel_group']='search_ai';pipeline.trace.append(row)
        else:
            exhausted = bool(policy and ('A4' not in policy.allowed or sum(r['provider_calls'] for r in policy.records) >= policy.max_calls or policy.remaining() <= 0))
            if not eligible_intent or exhausted:
                pipeline.skip('Q3', '보조 해석', 1, 'ai_disabled' if self.ai_disabled else 'ai_budget_exhausted' if exhausted else 'insufficient_residual')
                pipeline.trace[-1].update(unresolved=[parsed['residual']] if parsed['residual'] else [], added_conditions={})
            else:
                parsed,row=intent();pipeline.trace.append(row)
        if mode == "keyword" and not request.query.strip():
            for stage, name in (("Q5", "검색"), ("Q6", "조건 필터"), ("Q7", "결합")):
                pipeline.skip(stage, name, 0, "image_embedding_unavailable")
            raise SearchFailure(503, "image_embedding_unavailable", pipeline.trace)
        if self.photo_color_config and self.photo_color_config.get('semantic') and image is not None:
            started=time.perf_counter()
            photo_observation=photo_attributes.observe(self.ai,image,self.photo_color_config,
                                                       self.ai_disabled or 'image' not in used)
            q4=next(row for row in pipeline.trace if row['stage']=='Q4')
            q4['photo_observation']=photo_observation
            q4['photo_observation_ms']=(time.perf_counter()-started)*1000
            q4['ms']+=q4['photo_observation_ms']
        photo_context=(photo_attributes.context(photo_observation,parsed,used,self.modes,self.photo_color_config)
                       if photo_observation and self.photo_color_config.get('semantic') else
                       photo_color.ranking_context(photo_observation,parsed,used,self.modes))
        merge = mode == "vector" and bool(parsed["categories_l2"] or parsed["category_l1"] or parsed["colors"])
        def retrieve():
            if mode == "keyword":
                return keyword_candidates(self.catalog, parsed, spans, self.modes)
            limit=photo_context.get('candidate_limit') if photo_context else None
            found = vector_candidates(self.catalog, vector,limit) if limit else vector_candidates(self.catalog, vector)
            return merge_candidates(found, keyword_candidates(self.catalog, parsed, spans, self.modes, KEYWORD_MERGE_LIMIT)) if merge else found
        candidates = pipeline.step("Q5", "후보 검색", len(self.catalog.items) if mode == "keyword" else len(self.catalog.ids),
                                   "fallback" if mode == "keyword" else "index", retrieve, len,
                                   search_mode="hybrid" if merge else mode, keyword_merge_limit=KEYWORD_MERGE_LIMIT if merge else 0)
        if photo_context:
            pipeline.trace[-1]['photo_candidate_limit']=photo_context.get('candidate_limit')
        ranked, details = pipeline.step("Q6", "조건 필터·정렬", len(candidates), "rule",
            lambda: rank_candidates(candidates, self.catalog, parsed, self.modes, request.top_k, mode, request.target_audience, request.preference_mode=='style_v2',
                                    photo_context, self.photo_color_config),
            lambda value: len(value[0]))
        pipeline.trace[-1].update(details)
        pipeline.trace[-1]['customer_guidance']=customer_guidance(parsed,spans,mode=='vector' and 'text' in used)
        def join():
            results = []
            for candidate in ranked:
                item = self.catalog.items[candidate["item_id"]]
                public = {key: value for key,value in item.items() if key not in ("source_image_url", "search_text")}
                results.append({**public, **candidate, "image_url": f"/api/images/{item['item_id']}?size=thumb"})
            return results
        results = pipeline.step("Q7", "상품 결합", len(ranked), "store", join, len)
        return {"catalog_version": self.catalog.version, "parsed_query": parsed, "results": results,
                **({'photo_conditions': details['photo_conditions']} if photo_context else {}),
                "search_mode": "hybrid" if merge else mode, "trace": pipeline.trace,
                "degraded": (["ai_embedding"] if mode == "keyword" else ["ai_embedding_partial"] if failures else [])+(["ai_interpretation"] if any(t['stage']=='Q3' and t.get('status')=='fallback' for t in pipeline.trace) else [])+(["redis"] if any(t.get("note")=="redis_unavailable" for t in pipeline.trace) else []),
                "ai": {"records": parallel_ai.response_records(policy), "provider_calls": sum(r["provider_calls"] for r in policy.records) if policy else 0}}
