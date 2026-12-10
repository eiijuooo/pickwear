"""External M4 API, excluding outfit/admin/UI routes."""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import time
from uuid import uuid4
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from common.pipeline import MILLISECONDS
from common import request_boundary
from common.http_json import json_response
from common.schema import (OnboardingRequest,SelectRequest,EventRequest,ExplainRequest,PublicSearchRequest,PersonalizedSearchRequest,RecommendRequest)
from common.redis_state import RedisState,StateUnavailable
from common.ai_policy import AIPolicy,request_policy,GENERATION_SECONDS
from common.ai_gateway import configuration,public_configuration,prepare_sdk,close_clients
from common.object_store import StoreUnavailable
from rec_models.catalog import RecCatalog
from search_engine.config import data_path
from api_gateway.service import GatewayService,GatewayError,Work
from api_gateway.storage import Images,HTTP_CACHE_SECONDS
from api_gateway import accounts,style_profiles
from api_gateway import member_auth, closet, wishlist
from common.style_schema import StyleSelect
from api_gateway import outfit_service
from api_gateway.catalog_client import require_swap_guard, CAPABILITY_HEADER
from api_gateway import admin,observations
from api_gateway.admin_catalog import catalog_summary
from api_gateway.persona_presentation import presented_personas
from common.outfit_schema import OutfitRequest,OutfitSwapRequest

MAX_BODY_BYTES=8*1024*1024
LATENCY_SAMPLES=1000
ROOT=Path(__file__).resolve().parents[1]
POST_MODELS={"/api/onboarding":OnboardingRequest,"/api/onboarding/select":SelectRequest,
             "/api/search":PublicSearchRequest,"/api/personalized-search":PersonalizedSearchRequest,
             "/api/explain-results":ExplainRequest,"/api/events":EventRequest}
POST_MODELS.update({'/api/budget-set':OutfitRequest,'/api/outfit/swap':OutfitSwapRequest,'/api/style-profile':StyleSelect})


def create_app(service=None):
    @asynccontextmanager
    async def lifespan(app):
        configuration()
        await run_in_threadpool(prepare_sdk)
        if app.state.service is None:
            try:
                registry_path=ROOT/"persona/persona_registry.json"
                catalog=await run_in_threadpool(RecCatalog,data_path(),registry_path)
                images=Images(data_path(),catalog.version)
                try:await run_in_threadpool(images.ensure_upload_lifecycle)
                except (StoreUnavailable,OSError):pass
                app.state.service=GatewayService(catalog,json.loads(registry_path.read_text(encoding="utf-8")),RedisState(),images)
                app.state.service.admin_catalog=await run_in_threadpool(catalog_summary,catalog,data_path())
            except (OSError,ValueError,KeyError,StoreUnavailable):pass
        yield
        await run_in_threadpool(close_clients)
        if app.state.service:await app.state.service.client.client.aclose()
    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.state.service=service
    def respond(request,body,status=200):
        work=request.state.work;svc=app.state.service
        request.state.observed_ai_count=body.get("ai",{}).get("provider_calls") if request.url.path in observations.AI_PATHS else 0
        stage="Q9" if request.url.path in ("/api/search","/api/personalized-search") else "response"
        content=work.pipe.step(stage,"응답 조립",1,"rule",lambda:{**body,"request_id":work.request_id,
                 "catalog_version":svc.catalog.version if svc else None,"trace":work.pipe.trace,"degraded":sorted(work.degraded)})
        response=json_response(content,status_code=status)
        response.headers['Cache-Control']='no-store'
        return response
    @app.middleware("http")
    async def envelope(request,call_next):
        request.state.work=Work(str(uuid4()));work=request.state.work
        start=time.perf_counter()
        current=app.state.service
        boundary=request_boundary.begin('gateway',request.url.path,work.request_id,
            current.catalog.version if current else None)
        origins=(os.environ.get("CORS_ORIGINS") or configuration().get("CORS_ORIGINS") or "http://localhost:5173").split(",")
        origin=request.headers.get("origin")
        def cors(response):
            if origin in origins:
                response.headers.update({"Access-Control-Allow-Origin":origin,"Vary":"Origin",
                    "Access-Control-Expose-Headers":"X-Request-ID,X-Catalog-Version,X-Trace"})
            return response
        try:
            if request.method=="OPTIONS" and origin in origins:
                response=respond(request,{"preflight":True})
                response.headers.update({"Access-Control-Allow-Methods":"GET,POST,OPTIONS","Access-Control-Allow-Headers":"Content-Type,"+CAPABILITY_HEADER})
                return cors(response)
            if request.method=="POST":
                body=bytearray()
                async for part in request.stream():
                    body.extend(part)
                    if len(body)>MAX_BODY_BYTES:raise GatewayError(413,"request_too_large")
                request._body=bytes(body)
            allowed={"A4"} if request.url.path in ("/api/onboarding","/api/admin/onboarding-compare") else {"A5"} if request.url.path=="/api/explain-results" else set()
            policy=AIPolicy(work.request_id,frozenset(allowed),time.time()+GENERATION_SECONDS,max_calls=1 if allowed else 0)
            with request_policy(policy):
                request.state.ai_policy=policy
                return cors(await call_next(request))
        except GatewayError as error:
            return cors(respond(request,{"error":error.error,**error.details},error.status))
        except Exception:
            work.pipe.trace.append({"stage":"transport","source":"fallback","status":"failed","in":1,"out":0,"ms":(time.perf_counter()-start)*MILLISECONDS})
            return cors(respond(request,{"error":"internal_error"},500))
        finally:
            svc=app.state.service
            if svc:
                endpoint=getattr(request.scope.get("route"),"path","unknown")
                elapsed=(time.perf_counter()-start)*MILLISECONDS
                def metrics():
                    def build(p):
                        p.incr(svc.state.key("metrics:requests"))
                        key=svc.state.key("metrics:latency:"+endpoint)
                        p.lpush(key,elapsed);p.ltrim(key,0,LATENCY_SAMPLES-1)
                    svc.state.run(build)
                    observations.record(svc.state,request.url.path,work,getattr(request.state,"observed_ai_count",None if request.url.path in observations.AI_PATHS else 0))
                try:await run_in_threadpool(metrics)
                except StateUnavailable:pass
            request_boundary.finish(boundary)
    @app.exception_handler(HTTPException)
    async def route_error(request,error):return respond(request,{"error":"route_not_found" if error.status_code==404 else "method_not_allowed"},error.status_code)
    @app.exception_handler(GatewayError)
    async def domain_error(request,error):return respond(request,{"error":error.error,**error.details},error.status)
    @app.exception_handler(RequestValidationError)
    async def invalid_input(request,error):return respond(request,{"error":"invalid_request"},422)
    def require():
        if app.state.service is None:raise GatewayError(503,"catalog_unavailable")
        return app.state.service
    member_auth.register_routes(app,require,respond)
    closet.register_routes(app,require,respond)
    wishlist.register_routes(app,require,respond)
    @app.api_route('/api/admin/{path:path}',methods=['GET','POST'])
    async def admin_route(path:str,request:Request):
        return respond(request,await admin.handle(require(),request,path))
    async def post(request:Request):
        svc=require();work=request.state.work;start=time.perf_counter()
        try:payload=POST_MODELS[request.url.path].model_validate(await request.json()).model_dump()
        except (ValidationError,ValueError,UnicodeDecodeError):
            work.pipe.trace.append({"stage":"input","source":"rule","status":"failed","in":1,"out":0,"ms":(time.perf_counter()-start)*MILLISECONDS})
            raise GatewayError(422,"invalid_request") from None
        work.pipe.trace.append({"stage":"input","source":"rule","status":"executed","in":1,"out":1,"ms":(time.perf_counter()-start)*MILLISECONDS})
        path=request.url.path
        if payload.get('user_id'):
            payload['user_id']=await member_auth.bind_user(svc,request,payload['user_id'],mutation=True)
        if getattr(svc,'members',None) and not payload.get('user_id') and path in ('/api/search','/api/personalized-search'):
            member=await member_auth.current(svc,request,required=member_auth.COOKIE in request.cookies,mutation=member_auth.COOKIE in request.cookies)
            if member:request.state.ai_policy.member_id=member['id']
        if getattr(svc,'members',None) and path in ('/api/onboarding','/api/onboarding/select') and await run_in_threadpool(svc.members.exists,payload.get('user_id','')):
            raise member_auth.MemberError(409,'account_style_settings_required')
        try:
            if path=="/api/style-profile":result=await style_profiles.select(svc,payload,work)
            elif path=="/api/onboarding":result=await accounts.onboarding(svc,payload,work)
            elif path=="/api/onboarding/select":result=await accounts.select(svc,payload,work)
            elif path=="/api/events":result=await accounts.event(svc,payload,work)
            elif path=="/api/explain-results":result=await accounts.explain(svc,payload,work)
            elif path=='/api/budget-set':result=await outfit_service.budget_set(svc,payload,work)
            elif path=='/api/outfit/swap':
                require_swap_guard(request.headers,svc.catalog.manifest)
                result=await outfit_service.swap(svc,payload,work)
            else:result=await svc.search(payload,work,path=="/api/personalized-search")
        except (ValueError,ValidationError):raise GatewayError(422,"invalid_request") from None
        if path not in ("/api/search","/api/personalized-search"):
            records=request.state.ai_policy.records
            result["ai"]={"records":records,"provider_calls":sum(r["provider_calls"] for r in records)}
        return respond(request,result)
    for path in POST_MODELS:app.add_api_route(path,post,methods=["POST"])

    @app.get("/api/recommend")
    async def recommend(request:Request):
        svc=require();payload=dict(request.query_params)
        try:
            if "top_n" in payload:payload["top_n"]=int(payload["top_n"])
            if "expected_feature_version" in payload:payload["expected_feature_version"]=int(payload["expected_feature_version"])
            for key in list(payload):
                if key.endswith("_weight"):payload[key]=float(payload[key])
            if any(k in payload for k in ("record_impressions","recent_clicks","persona_scores","session_interest")):raise ValueError()
            parsed=RecommendRequest.model_validate(payload)
            await member_auth.bind_user(svc,request,parsed.user_id)
            result=await svc.recommend(parsed.model_dump(exclude_unset=True),request.state.work)
            result["ai"]={"provider_calls":0,"policy":"forbidden"}
            return respond(request,result)
        except (ValidationError,ValueError):raise GatewayError(422,"invalid_request") from None
    @app.get('/api/styles')
    async def styles(request:Request):
        return respond(request,await style_profiles.registry(require(),request.state.work))
    @app.get("/api/personas")
    async def personas(request:Request):
        svc=require();result=await request.state.work.step("personas","페르소나 레지스트리","store",lambda:presented_personas(svc.registry),out=len)
        return respond(request,{"personas":result,"default_scores":svc.registry["onboarding"]["default_scores"],"questions":svc.registry["onboarding"]["questions"]})
    @app.get("/api/features/{user_id}")
    async def features(user_id:str,request:Request):
        svc=require();await member_auth.bind_user(svc,request,user_id)
        result,source=await svc.features_for(user_id,request.state.work)
        return respond(request,{"features":result,"persona_source":source})
    @app.get("/api/items/{item_id}")
    async def item(item_id:str,request:Request):
        svc=require()
        if item_id not in svc.catalog.items:raise GatewayError(404,"item_not_found")
        result=await request.state.work.step("item","발행 상품 조회","store",lambda:{k:v for k,v in svc.catalog.items[item_id].items() if k not in ("source_image_url","search_text")})
        return respond(request,{"item":{**result,"image_url":f"/api/images/{item_id}?size=thumb"}})
    @app.get("/api/images/{item_id}")
    async def image(item_id:str,request:Request,size:str="thumb"):
        svc=require();work=request.state.work
        if size not in ("thumb","original"):raise GatewayError(422,"invalid_image_size")
        if item_id not in svc.catalog.items:raise GatewayError(404,"item_not_found")
        try:body,content_type=await work.step("image","객체 이미지 조회","store",lambda:svc.images.get(item_id,size))
        except KeyError:raise GatewayError(404,"image_not_found") from None
        except StoreUnavailable:work.degraded.add("minio");raise GatewayError(503,"image_unavailable") from None
        trace=base64.urlsafe_b64encode(json.dumps(work.pipe.trace,ensure_ascii=False).encode()).decode()
        return Response(body,media_type=content_type,headers={"Cache-Control":f"max-age={HTTP_CACHE_SECONDS}",
            "X-Request-ID":work.request_id,"X-Catalog-Version":svc.catalog.version,"X-Trace":trace})
    @app.get("/health")
    async def health(request:Request):
        svc=require();work=request.state.work
        async def check_service(name,url):
            start=time.perf_counter();ok=await svc.client.health(url,svc.catalog.version)
            work.pipe.trace.append({"stage":name,"source":"store","status":"executed" if ok else "failed",
                "in":1,"out":int(ok),"ms":(time.perf_counter()-start)*MILLISECONDS})
            return ok
        search,rec=await asyncio.gather(check_service("search",svc.search_url),check_service("rec",svc.rec_url))
        dependencies={"search":search,"rec":rec}
        for name,call in (("redis",lambda:svc.state.run(lambda p:p.ping())),("minio",lambda:svc.images.store.call("head_bucket"))):
            try:await work.step(name,name+" 상태","store",call);dependencies[name]=True
            except (StateUnavailable,StoreUnavailable):dependencies[name]=False
        work.degraded.update(k for k,v in dependencies.items() if not v)
        return respond(request,{"status":"ok" if all(dependencies.values()) else "degraded","dependencies":dependencies,"counts":svc.catalog.counts,
            'ai_configuration':public_configuration()})
    return app


app=create_app()
