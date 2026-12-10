"""Internal HTTP API on 8002. All responses, including errors, have metadata."""
from contextlib import asynccontextmanager
import json
import os
from time import perf_counter
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from common.catalog import Catalog
from common.http_json import json_response
from common.ai_gateway import configuration,public_configuration,prepare_sdk,close_clients
from common.ai_policy import search_policy, request_policy
from common.photo_search_policy import applies as photo_request
from common.ai_identity import verified
from common.redis_state import RedisState
from search_engine.intent_cache import IntentCache
from common.pipeline import Pipeline, MILLISECONDS
from common.schema import CrossRequest
from search_engine.config import data_path, modes_from_env
from search_engine.engine import SearchEngine, SearchFailure
from search_engine.retrieval import cross_similarity

MAX_BODY_BYTES = 8 * 1024 * 1024


def create_app(engine=None):
    @asynccontextmanager
    async def lifespan(app):
        configuration()
        await run_in_threadpool(prepare_sdk)
        if app.state.engine is None:
            try:
                catalog = Catalog(data_path())
                app.state.engine = SearchEngine(catalog, modes_from_env(), ai_disabled=os.environ.get("AI_DISABLED", "1") == "1",
                                                intent_cache=IntentCache(RedisState(),catalog.version))
            except (OSError, ValueError, KeyError, RuntimeError):
                app.state.load_error = "catalog_unavailable"
        yield
        await run_in_threadpool(close_clients)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine, app.state.load_error = engine, None

    def respond(request, body, status=200):
        current = app.state.engine
        content = {"request_id": request.state.request_id,
                   "catalog_version": current.catalog.version if current else None,
                   "trace": [], **body}
        return json_response(content, status_code=status)

    @app.middleware("http")
    async def envelope(request, call_next):
        request.state.request_id = request.headers.get('X-Request-ID') or str(uuid4())
        start = perf_counter()
        try:
            if request.method == "POST":
                body = bytearray()
                async for part in request.stream():
                    body.extend(part)
                    if len(body) > MAX_BODY_BYTES:
                        return respond(request, {"error": "request_too_large", "trace": [
                            {"stage": "Q1", "name": "입력 검증", "in": 1, "out": 0, "source": "rule",
                             "status": "failed", "ms": (perf_counter()-start)*MILLISECONDS}]}, 413)
                request._body = bytes(body)
            return await call_next(request)
        except Exception:
            return respond(request, {"error": "internal_error", "trace": [
                {"stage": "transport", "source": "fallback", "status": "failed", "in": 1, "out": 0,
                 "ms": (perf_counter()-start)*MILLISECONDS}]}, 500)

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        return respond(request, {"error": "route_not_found" if error.status_code == 404 else "method_not_allowed"}, error.status_code)

    async def payload(request):
        start = perf_counter()
        try:
            return await request.json()
        except (ValueError, UnicodeDecodeError):
            raise SearchFailure(422, "invalid_json", [{"stage": "Q1", "source": "rule", "status": "failed",
                               "in": 1, "out": 0, "ms": (perf_counter()-start)*MILLISECONDS}]) from None

    @app.get("/health")
    async def health(request: Request):
        pipeline = Pipeline()
        current = app.state.engine
        counts = pipeline.step("health", "카탈로그 상태", 1, "store", lambda: current.catalog.counts if current else {})
        return respond(request, {"status": "ok" if current else "unavailable", "counts": counts,
                                 "ai_disabled": current.ai_disabled if current else True,
                                 "ai_integration": "gateway_contract_M4", "external_ai_calls": 0 if current and current.ai_disabled else None,
                                 "model_and_version_verified": current.catalog.model_verified if current else False,
                                 'ai_configuration':public_configuration(),
                                 'photo_color_policy':{'enabled':bool(current and current.photo_color_config),
                                     'version':current.photo_color_config['version'] if current and current.photo_color_config else None,
                                     'sha256':current.photo_color_config['sha256'] if current and current.photo_color_config else None},
                                 "trace": pipeline.trace}, 200 if current else 503)

    @app.post("/search")
    async def search(request: Request):
        if app.state.engine is None:
            return respond(request, {"error": "catalog_unavailable", "degraded": ["search"]}, 503)
        try:
            data = await payload(request)
            deadline = request.headers.get("X-Deadline-Unix")
            policy = search_policy(request.headers.get("X-Request-ID",request.state.request_id),
                float(deadline) if deadline else None, request.headers.get("X-AI-Allow","1") == "1",
                photo=photo_request(data))
            policy.member_id=verified(request.headers)
            with request_policy(policy):
                result = await run_in_threadpool(app.state.engine.search, data)
            return respond(request, result)
        except SearchFailure as error:
            return respond(request, {"error": error.reason, "trace": error.trace}, error.status)

    @app.post("/cross-similarity")
    async def cross(request: Request):
        if app.state.engine is None:
            return respond(request, {"error": "catalog_unavailable", "degraded": ["search"]}, 503)
        pipeline = Pipeline()
        try:
            data = await payload(request)
            parsed = pipeline.step("Q1", "ID 입력 검증", 1, "rule", lambda: CrossRequest.model_validate(data))
            result = pipeline.step("cross", "교차 유사도", len(parsed.item_ids), "index",
                lambda: cross_similarity(app.state.engine.catalog, parsed.item_ids), lambda value: len(value["similarities"]))
            return respond(request, {**result, "trace": pipeline.trace})
        except SearchFailure as error:
            return respond(request, {"error": error.reason, "trace": error.trace}, error.status)
        except ValidationError:
            return respond(request, {"error": "invalid_request", "trace": pipeline.trace}, 422)
    return app


app = create_app()
