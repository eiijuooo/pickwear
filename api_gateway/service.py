"""Gateway orchestration: feature-version cache, constrained fallback, Q8 blend."""
import hashlib
import json
import os
import asyncio
from pathlib import Path
from time import perf_counter
from starlette.concurrency import run_in_threadpool
from common.pipeline import Pipeline,MILLISECONDS
from common import ai_gateway
from common.photo_search_policy import applies as photo_request, PHOTO_SEARCH_SECONDS
from common.schema import RecommendRequest
from common.style_policy import StyleStore, enabled, MODE
from api_gateway import style_profiles
from common.redis_state import StateUnavailable
from common.object_store import StoreUnavailable
from rec_models.profile import prepare,persona_fit
from rec_models.candidate_service import eligible
from search_engine.validation import validate_request
from search_engine.config import modes_from_env
from search_engine.retrieval import category_match,color_match,recent_key
from api_gateway.features import Features,RECOMMEND_TTL
from api_gateway import explanation_evidence
from api_gateway.transport import InternalClient,DependencyUnavailable,VersionMismatch,SearchUnavailable,SEARCH_TIMEOUT,REC_TIMEOUT

BLEND_BASE=0.08
BLEND_RANGE=0.32
INTENT_BONUS=0.25


class GatewayError(RuntimeError):
    def __init__(self,status,error,details=None):self.status,self.error,self.details=status,error,details or {}


class Work:
    def __init__(self,request_id):
        self.request_id=request_id;self.pipe=Pipeline();self.degraded=set()
    async def step(self,stage,name,source,call,count=1,out=lambda v:1):
        return await run_in_threadpool(self.pipe.step,stage,name,count,source,call,out)


class GatewayService:
    def __init__(self,catalog,registry,state,images,client=None):
        self.catalog,self.registry,self.state,self.images=catalog,registry,state,images
        self.features=Features(state);self.client=client or InternalClient();self.modes=modes_from_env()
        self.styles=StyleStore(catalog) if enabled() else None
        from api_gateway.member_auth import configured_store
        self.members=configured_store()
        self.search_url=os.environ.get("SEARCH_ENGINE_URL","http://localhost:8002")
        self.rec_url=os.environ.get("REC_MODELS_URL","http://localhost:8003")
    async def features_for(self,user,work):
        if self.members and await work.step('account_owner','계정 설정 소유자','store',lambda:self.members.exists(user)):
            prefs,version=await work.step('member_profile','영속 설정 조회','store',lambda:self.members.profile(user))
            return {'preferences':prefs or {},'feature_version':version,'style_version':version,
                    'recent_clicks':[],'session_interest':{},'persona_scores':{}},'style_v2' if prefs else 'default'
        try:features=await work.step("features","사용자 피처","store",lambda:self.features.read(user))
        except StateUnavailable:
            features={"recent_clicks":[],"session_interest":{},"persona_scores":{},"feature_version":0,"preferences":{}}
            work.degraded.add("redis");work.pipe.trace[-1].update(status="fallback",source="fallback")
        if self.styles:
            try:
                prefs,version=await work.step('style_profile','스타일 설정 조회','store',lambda:style_profiles.read_profile(self.state,user))
            except StateUnavailable:
                raise GatewayError(503,'style_profile_unavailable') from None
            features['style_version']=version
            if prefs:
                if 'redis' in work.degraded:raise GatewayError(503,'style_profile_unavailable')
                features.update(preferences=prefs,feature_version=version,recent_clicks=[],session_interest={},persona_scores={})
                return features,'style_v2'
        valid={p["key"] for p in self.registry["personas"]}
        scores={k:v for k,v in features["persona_scores"].items() if k in valid and v>0}
        source="stored" if scores else "default"
        features["persona_scores"]=scores or dict(self.registry["onboarding"]["default_scores"])
        return features,source
    async def cache_get(self,key,work):
        try:
            result=await work.step("cache","추천 캐시","cache",lambda:self.state.get(key))
            from common.catalog_eligibility import cached_ids, blocked
            if result is not None and any(blocked(self.catalog, item, 'recommend') for item in cached_ids(result)):
                result = None
                work.pipe.trace[-1]['note'] = 'catalog_eligibility_cache_bypass'
            work.pipe.trace[-1].update(status="hit" if result is not None else "miss",out=int(result is not None))
            await run_in_threadpool(self.state.increment,"metrics:cache:hit" if result is not None else "metrics:cache:miss")
            return result
        except StateUnavailable:
            work.degraded.add("redis");work.pipe.trace[-1].update(status="fallback",note="cache_bypass");return None
    def fallback(self,payload,candidates=None):
        if payload.get('preference_mode')==MODE:
            from rec_models.style_service import recommend_style
            request=RecommendRequest.model_validate({**payload,**({'candidates':candidates} if candidates is not None else {})})
            return recommend_style(self,request,candidates is not None)
        request=RecommendRequest.model_validate(payload);profile=prepare(request,self.catalog.registry)
        fits=persona_fit(self.catalog,profile["ratios"]);allowed=eligible(self.catalog,request,self.modes,'search' if candidates is not None else 'recommend')
        if candidates is not None:allowed&={r["item_id"] for r in candidates}
        ids=sorted(allowed,key=lambda k:(-fits[k],-recent_key(self.catalog.items[k]),k))[:request.top_n]
        maximum=max((fits[k] for k in ids),default=0)
        rows=[]
        for i,key in enumerate(ids,1):
            item={k:v for k,v in self.catalog.items[key].items() if k not in ("search_text","source_image_url")}
            rows.append({**item,"product_id":key,"score":fits[key]/maximum if maximum else 0,"raw_score":fits[key],
                "persona_fit":fits[key],"rank":i,"reason":"fallback_persona","is_exploration":False,
                "score_components":{"persona_fit":fits[key]},"image_url":f"/api/images/{key}?size=thumb"})
        return {"recommendations":rows,"applied_weights":profile["weights"],"model_type":"rule_fallback"}
    async def impressions(self,user,rows,work):
        if self.members:
            from api_gateway.member_store import MemberError
            try:
                if await work.step('account_owner','회원 노출 기록 경로','store',lambda:self.members.exists(user)):
                    await work.step('member_impressions','회원 노출 보관','store',
                        lambda:self.members.event(user,work.request_id,'impression',[r['item_id'] for r in rows]))
                    return
            except MemberError:
                work.degraded.add('member_activity');work.pipe.trace[-1].update(status='skipped',note='not_confirmed')
                return
        try:
            result=await work.step("impressions","응답 노출 기록","store",lambda:self.features.impressions(user,[r["item_id"] for r in rows],work.request_id),len(rows))
            work.pipe.trace[-1]["status"]="recorded" if result else "deduplicated"
        except StateUnavailable:
            work.degraded.add("redis");work.pipe.trace[-1].update(status="skipped",note="not_confirmed")
    async def internal(self,which,path,payload,work):
        start=perf_counter()
        seconds = (PHOTO_SEARCH_SECONDS if path == '/search' and photo_request(payload) else SEARCH_TIMEOUT) if which == 'search' else REC_TIMEOUT
        try:
            result=await self.client.call(self.search_url if which=="search" else self.rec_url,path,payload,
                self.catalog.version,work.request_id,seconds,
                ai_allowed=which=="search" and ai_gateway.configuration().get("AI_DISABLED","1")!="1",
                redis_unavailable='redis' in work.degraded)
            work.pipe.trace.append({"stage":which,"source":"store","status":"executed","in":1,"out":1,
                "ms":(perf_counter()-start)*MILLISECONDS,"attempts":result.get("internal_attempts",1),
                "retry_history":result.get("internal_retry_history",[])})
            work.pipe.trace[-1].update(result.get('internal_timing',{}))
            work.pipe.trace.extend({**t,"service":which} for t in result.get("trace",[]))
            work.degraded.update(result.get("degraded",[]))
            return {k:v for k,v in result.items() if k not in ("trace","request_id","catalog_version","degraded")}
        except SearchUnavailable as error:
            work.pipe.trace.append({'stage':which,'source':'fallback','status':'failed','in':1,'out':0,
                'ms':(perf_counter()-start)*MILLISECONDS,'note':'image_embedding_unavailable'})
            work.pipe.trace.extend({**row,'service':which} for row in error.details.get('trace',[]))
            raise
        except DependencyUnavailable as error:
            work.pipe.trace.append({"stage":which,"source":"fallback","status":"failed","in":1,"out":0,
                "ms":(perf_counter()-start)*MILLISECONDS,"note":"catalog_version_mismatch" if isinstance(error,VersionMismatch) else "dependency_unavailable"});raise
    async def recommend(self,params,work):
        if params.get('freshness_weight') is not None:
            params={k:v for k,v in params.items() if k!='freshness_weight'}
            work.pipe.trace.append({'stage':'compatibility','source':'rule','status':'skipped','in':1,'out':0,'ms':0,'ignored_fields':['freshness_weight']})
        features,source=await self.features_for(params["user_id"],work)
        params=style_profiles.guard(self,params,features)
        payload={**params,"recent_clicks":features["recent_clicks"],"session_interest":features["session_interest"],
                 "persona_scores":features["persona_scores"],"record_impressions":False}
        for k in ("target_audience","preferred_fit"):
            if k not in payload and features["preferences"].get(k):payload[k]=features["preferences"][k]
        request=RecommendRequest.model_validate(payload);payload=request.model_dump()
        identity=[self.catalog.version,features["feature_version"],payload,self.modes]
        key="cache:recommend:"+params["user_id"]+":"+hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
        result=await self.cache_get(key,work) if "redis" not in work.degraded else None
        hit=result is not None
        if hit:
            # Cached transport metadata describes creation, not this HTTP request.
            transport_keys=("internal_timing","internal_attempts","internal_retry_history")
            provenance={k:v for k,v in result.items() if k in transport_keys}
            result={k:v for k,v in result.items() if k not in transport_keys}
            if provenance:
                result["cache_origin"]={"scope":"cache_creation_only","transport":provenance}
        if result is None:
            try:result=await self.internal("rec","/recommend",payload,work)
            except DependencyUnavailable:
                work.degraded.add("rec");result=await work.step("fallback","페르소나 대체 추천","fallback",lambda:self.fallback(payload))
            if not work.degraded:
                try:await run_in_threadpool(self.state.set,key,result,RECOMMEND_TTL)
                except StateUnavailable:work.degraded.add("redis")
        await self.impressions(params["user_id"],result["recommendations"],work)
        try:
            await work.step('explanation_evidence','추천 설명 근거 저장','store',lambda:self.state.set(
                explanation_evidence.key(params['user_id'],work.request_id),
                explanation_evidence.snapshot(result['recommendations'],self.catalog.version,source),
                explanation_evidence.EVIDENCE_TTL))
        except StateUnavailable:work.degraded.add('explanation_evidence')
        return {**result,**({"applied_style":self.styles.context(features["preferences"],features["feature_version"])} if source==MODE else {}),"cache_hit":hit,"persona_source":source,"feature_version":features["feature_version"],
                "applied_persona_scores":features["persona_scores"]}
    async def search(self,params,work,personalized=False):
        style_features=None
        if params.get('preference_mode')==MODE:
            if not params.get('user_id'):raise GatewayError(422,'style_user_id_required')
            style_features,source=await self.features_for(params['user_id'],work)
            params=style_profiles.guard(self,params,style_features)
        payload={k:v for k,v in params.items() if k in ("query","image_base64","top_k","target_audience","preference_mode")}

        if payload.get('target_audience')=='all':payload['target_audience']=None
        _,image=await work.step("upload_validation","검색 입력 검증","rule",lambda:validate_request(payload))
        input_kind='hybrid' if image is not None and payload.get('query','').strip() else 'image' if image is not None else 'text'
        try:
            await run_in_threadpool(self.state.increment,'metrics:search_attempt:'+input_kind)
            work.pipe.trace[-1]['search_attempt_counted']=True
        except StateUnavailable:
            work.pipe.trace[-1]['search_attempt_counted']=False
        work.pipe.trace[-1]['input_kind']=input_kind
        upload_id=None
        if image is not None:
            try:upload_id=await work.step("upload","업로드 저장","store",lambda:self.images.upload(image))
            except StoreUnavailable:work.degraded.add("minio");raise GatewayError(503,"upload_store_unavailable")
        try:
            if personalized:
                result,profile_result=await asyncio.gather(self.internal('search','/search',payload,work),
                    self.features_for(params['user_id'],work),return_exceptions=True)
                if isinstance(result,Exception):raise result
                if isinstance(profile_result,Exception):raise profile_result
                features,source=profile_result
                for row in work.pipe.trace:
                    if row['stage'] in ('search','features'):row['parallel_group']='search_and_features'
            else:result=await self.internal("search","/search",payload,work)
        except VersionMismatch:raise GatewayError(503,"catalog_version_mismatch",{"upload_id":upload_id,"ai":await self.search_ai_count(work)})
        except SearchUnavailable:
            work.degraded.add('search')
            raise GatewayError(503,'image_embedding_unavailable',{'upload_id':upload_id,'ai':await self.search_ai_count(work)}) from None
        except DependencyUnavailable:
            work.degraded.add("search");raise GatewayError(503,"검색을 일시적으로 사용할 수 없습니다",{"upload_id":upload_id,"ai":await self.search_ai_count(work)})
        result["ai"]={**result.get("ai",{}),**await self.search_ai_count(work)}
        if not personalized:return {**result,"upload_id":upload_id}
        style_profiles.guard(self,params,features)
        if source==MODE:
            from api_gateway.style_search import finish_search
            return await finish_search(self,params,result,features,upload_id,work)
        rec_payload={"user_id":params["user_id"],"top_n":min(100,len(result["results"]) or 1),
            "recent_clicks":features["recent_clicks"],"session_interest":features["session_interest"],
            "persona_scores":features["persona_scores"],"preferred_terms":result["parsed_query"]["preferred_terms"],
            "avoid_terms":result["parsed_query"]["avoid_terms"],"record_impressions":False}
        rec_payload['target_audience']=params.get('target_audience') or 'all'
        try:reranked=await self.internal("rec","/rerank-candidates",{**rec_payload,"candidates":[{'item_id':r['item_id'],'score':r['score']} for r in result["results"]]},work)
        except DependencyUnavailable:
            work.degraded.add("rec");reranked=await work.step("fallback","입력 후보 내 대체 정렬","fallback",lambda:self.fallback(rec_payload,result["results"]))
        def blend():
            allowed={r["item_id"]:r for r in result["results"]}
            personal={r["item_id"]:r for r in reranked["recommendations"] if r["item_id"] in allowed}
            max_search=max((r["score"] for r in allowed.values()),default=0)
            max_personal=max((r.get("raw_score",r["score"]) for r in personal.values()),default=0)
            weight=BLEND_BASE+BLEND_RANGE*params.get("personalization_weight",0.7)
            rows=[]
            for key,p in personal.items():
                s=allowed[key];item=self.catalog.items[key]
                parts={"search":(1-weight)*s["score"]/max_search if max_search else 0,
                       "personal":weight*p.get("raw_score",p["score"])/max_personal if max_personal else 0,
                       "intent":INTENT_BONUS if category_match(item,result["parsed_query"],self.modes) and color_match(item,result["parsed_query"],self.modes) else 0}
                rows.append({**s,"personal_score":p.get("raw_score",p["score"]),"combined_score":sum(parts.values()),
                             "combined_components":parts,"personal_components":p.get("score_components",{})})
            return sorted(rows,key=lambda r:(-r["combined_score"],r["item_id"]))
        rows=await work.step("Q8","개인화 혼합","rule",blend,len(result["results"]),len)
        await self.impressions(params["user_id"],rows,work)
        return {**result,"similarity_results":result["results"],"personalized_results":rows,"upload_id":upload_id,
                "persona_source":source,"personal_blend":BLEND_BASE+BLEND_RANGE*params.get("personalization_weight",0.7),
                "applied_persona_scores":features["persona_scores"],"feature_version":features["feature_version"],
                "applied_weights":reranked.get("applied_weights",{})}
    async def search_ai_count(self,work):
        if ai_gateway.configuration().get("AI_DISABLED","1")=="1":
            return {"provider_calls":0,"count_source":"disabled_policy"}
        try:
            count=await work.step("ai_ledger","검색 재시도 포함 호출 수","store",lambda:self.state.get("ai:request:"+work.request_id+":calls"))
            return {"provider_calls":int(count or 0),"count_source":"shared_request_ledger"}
        except StateUnavailable:
            work.degraded.add("redis")
            return {"provider_calls":None,"count_source":"unavailable"}
