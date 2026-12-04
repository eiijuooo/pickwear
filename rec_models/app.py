"""8003 internal API; no gateway, onboarding or event endpoints."""
from contextlib import asynccontextmanager
import os
import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from common.schema import RecommendRequest, RerankRequest
from common.admin_schema import PreviewRequest
from rec_models.admin_preview import PreviewSessions,PreviewError
from common.pipeline import Pipeline, MILLISECONDS
from common import request_boundary
from common.http_json import json_response
from search_engine.config import data_path, modes_from_env
from rec_models.catalog import RecCatalog
from rec_models.bandit_store import BanditStore
from rec_models.recommend_service import RecommendService
from rec_models.rerank_bridge import DEFAULT_EXPLORATION_RATIO

MAX_BODY_BYTES = 2*1024*1024
PREVIEW_LOGGER = logging.getLogger('uvicorn.error')


def create_app(service=None):
    @asynccontextmanager
    async def lifespan(app):
        if app.state.service is None:
            try:
                registry = Path(os.environ.get("PERSONA_REGISTRY",Path(__file__).resolve().parents[1]/"persona/persona_registry.json"))
                catalog = RecCatalog(data_path(),registry)
                ratio = float(os.environ.get("EXPLORATION_RATIO",DEFAULT_EXPLORATION_RATIO))
                if not 0 <= ratio <= 1:
                    raise ValueError("invalid_exploration_ratio")
                app.state.service = RecommendService(catalog,BanditStore.from_env(),modes_from_env(),ratio)
            except (OSError,ValueError,KeyError,RuntimeError):
                app.state.load_error = "catalog_unavailable"
        yield
    app = FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.state.service,app.state.load_error = service,None
    app.state.previews=PreviewSessions()

    def respond(request,body,status=200):
        current = app.state.service
        return json_response({"request_id":request.state.request_id,
            "catalog_version":current.catalog.version if current else None,"trace":[],**body},status_code=status)

    @app.middleware("http")
    async def envelope(request,call_next):
        request.state.request_id = request.headers.get('X-Request-ID') or str(uuid4())
        start = perf_counter()
        request.state.received_at = start
        current=app.state.service
        boundary=request_boundary.begin('rec',request.url.path,request.state.request_id,
            current.catalog.version if current else None)
        try:
            if request.method == "POST":
                body = bytearray()
                async for part in request.stream():
                    body.extend(part)
                    if len(body) > MAX_BODY_BYTES:
                        return respond(request,{"error":"request_too_large","trace":[{"stage":"input","source":"rule",
                            "status":"failed","in":1,"out":0,"ms":(perf_counter()-start)*MILLISECONDS}]},413)
                request._body = bytes(body)
            return await call_next(request)
        except Exception:
            return respond(request,{"error":"internal_error","trace":[{"stage":"transport","source":"fallback",
                "status":"failed","in":1,"out":0,"ms":(perf_counter()-start)*MILLISECONDS}]},500)
        finally:
            request_boundary.finish(boundary)

    @app.exception_handler(HTTPException)
    async def route_error(request,error):
        return respond(request,{"error":"route_not_found" if error.status_code==404 else "method_not_allowed"},error.status_code)

    @app.get("/health")
    async def health(request:Request):
        pipe = Pipeline()
        current = app.state.service
        counts = pipe.step("health","카탈로그 상태",1,"store",lambda:current.catalog.counts if current else {})
        return respond(request,{"status":"ok" if current else "unavailable","counts":counts,
            "model_and_version_verified":current.catalog.model_verified if current else False,
            "ai_calls":0,"trace":pipe.trace},200 if current else 503)

    async def execute(request,rerank_only):
        pipe = Pipeline()
        if app.state.service is None:
            return respond(request,{"error":"catalog_unavailable","degraded":["rec"]},503)
        try:
            start = perf_counter()
            payload = await request.json()
            model = RerankRequest if rerank_only else RecommendRequest
            parsed = pipe.step("input","입력 검증",1,"rule",lambda:model.model_validate(payload))
            result = await run_in_threadpool(app.state.service.recommend,parsed,rerank_only,
                redis_available=request.headers.get('X-Redis-Unavailable')!='1')
            result["trace"] = pipe.trace+result["trace"]
            return respond(request,result)
        except (ValidationError,ValueError,UnicodeDecodeError):
            trace = pipe.trace or [{"stage":"input","source":"rule","status":"failed","in":1,"out":0,
                                    "ms":(perf_counter()-start)*MILLISECONDS}]
            return respond(request,{"error":"invalid_request","trace":trace},422)

    @app.post('/admin-preview')
    async def preview(request:Request):
        if app.state.service is None:return respond(request,{'error':'catalog_unavailable'},503)
        try:
            started=perf_counter()
            parsed=PreviewRequest.model_validate(await request.json())
            submitted=perf_counter()
            def work():
                worker_started=perf_counter()
                value=app.state.previews.execute(app.state.service,parsed)
                value['preview_timing']['worker_queue_ms']=(worker_started-submitted)*MILLISECONDS
                value['preview_timing']['route_prepare_ms']=(submitted-started)*MILLISECONDS
                value['preview_timing']['receive_to_worker_ms']=(worker_started-request.state.received_at)*MILLISECONDS
                return value
            result=await run_in_threadpool(work)
            result['preview_timing']['route_wall_ms']=(perf_counter()-started)*MILLISECONDS
            # A caller may already have timed out; preserve timings without user input or credentials.
            PREVIEW_LOGGER.info('admin_preview request_id=%s route_ms=%.3f setup=%s stages_ms=%s',
                request.state.request_id,(perf_counter()-started)*MILLISECONDS,result.get('preview_timing'),
                {row['stage']:round(row['ms'],3) for row in result['trace']})
            return respond(request,result)
        except PreviewError as error:return respond(request,{'error':str(error)},409)
        except (ValidationError,ValueError):return respond(request,{'error':'invalid_request'},422)

    @app.post("/recommend")
    async def recommend(request:Request):
        return await execute(request,False)

    @app.post("/rerank-candidates")
    async def rerank(request:Request):
        return await execute(request,True)
    return app


app = create_app()
