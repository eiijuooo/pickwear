"""Onboarding, event and explicit explanation operations."""
import hashlib
import json
from pathlib import Path
from common import ai_gateway
from common.ai_policy import CURRENT
from common.redis_state import StateUnavailable
from api_gateway.features import ONBOARDING_TTL,ONBOARDING_CACHE_TTL
from api_gateway.onboarding import analyze,normalize,interests
from api_gateway.service import GatewayError
from api_gateway import explanation_evidence
from common.catalog_policy import POLICY_VERSION

MAX_EXPLANATION_LENGTH=120
PROMPTS=Path(__file__).resolve().parents[1]/"common/prompts"


async def onboarding(service,payload,work):
    ignored=['newness_pref'] if payload.get('newness_pref') is not None else []
    payload={k:v for k,v in payload.items() if k!='newness_pref'}
    identity={k:v for k,v in payload.items() if k!="user_id"}
    config=ai_gateway.configuration()
    contract=[POLICY_VERSION,service.catalog.version,config.get("GENERATION_MODEL"),config.get("AI_DISABLED"),config.get('GENERATION_THINKING_LEVEL',ai_gateway.THINKING_LEVEL),
              hashlib.sha256((PROMPTS/"onboarding.txt").read_bytes()).hexdigest(),
              hashlib.sha256((PROMPTS/"onboarding.schema.json").read_bytes()).hexdigest(),service.registry['personas']]
    digest=hashlib.sha256(json.dumps([identity,service.registry["onboarding"],contract],sort_keys=True).encode()).hexdigest()
    key="cache:onboarding:"+digest
    result=None
    try:
        result=await work.step("onboarding_cache","온보딩 캐시","cache",lambda:service.state.get(key))
        work.pipe.trace[-1].update(status="hit" if result is not None else "miss",out=int(result is not None))
    except StateUnavailable:work.degraded.add("redis")
    if result is None:
        result=await work.step("onboarding","취향 분석","rule",lambda:analyze(payload,service.registry))
        work.pipe.trace[-1]["source"]="llm" if result["source"]=="rule+ai" else "rule"
        policy=CURRENT.get()
        if policy and policy.records and policy.records[-1]["status"]=="cache":work.pipe.trace[-1]["source"]="cache"
        if result.get("ai_fallback"):
            work.degraded.add("ai_interpretation")
            work.pipe.trace[-1].update(source="fallback",status="fallback",note=result["ai_fallback"])
        try:
            if not result.get('ai_fallback') or config.get('AI_DISABLED','1')=='1':
                await work.step("onboarding_cache_write","분석 캐시 저장","store",lambda:service.state.set(key,result,ONBOARDING_CACHE_TTL))
        except StateUnavailable:work.degraded.add("redis")
    if result.get("ai_fallback"):work.degraded.add("ai_interpretation")
    stored=True
    try:await work.step("onboarding_pending","임시 점수 저장","store",lambda:service.state.set("onboarding_scores:"+payload["user_id"],result,ONBOARDING_TTL))
    except StateUnavailable:stored=False;work.degraded.add("redis")
    if ignored:work.pipe.trace.append({'stage':'compatibility','source':'rule','status':'skipped','in':len(ignored),'out':0,'ms':0,'ignored_fields':ignored,'policy_version':POLICY_VERSION})
    return {**result,"stored":stored,"confirmed":False,'ignored_fields':ignored,'policy_version':POLICY_VERSION}


async def select(service,payload,work):
    valid=set(service.catalog.registry)
    provided={k:v for k,v in payload["persona_scores"].items() if k in valid and v>0}
    if not provided and payload.get("persona") in valid:provided={payload["persona"]:100}
    if not provided:raise GatewayError(422,"valid_persona_scores_required")
    scores=normalize(provided,service.registry);interest=interests(scores,service.registry)
    try:
        temporary=await work.step("pending","분석 설정 조회","store",lambda:service.state.get("onboarding_scores:"+payload["user_id"]))
        prefs={k:temporary.get(k) for k in ("target_audience","preferred_fit")} if temporary else {}
        await work.step("select","취향 확정·피처 버전 갱신","store",lambda:service.features.select(payload["user_id"],scores,interest,prefs))
    except StateUnavailable:
        work.degraded.add("redis");raise GatewayError(503,"preference_not_saved",{"stored":False})
    return {"stored":True,"persona_scores":scores,"session_interest":interest}


async def event(service,payload,work):
    item=service.catalog.items.get(payload.get("item_id"))
    if payload["event_type"]!="search" and item is None:raise GatewayError(404,"item_not_found")
    if getattr(service,'members',None) and await work.step('account_owner','회원 활동 경로','store',lambda:service.members.exists(payload['user_id'])):
        stored=await work.step('member_event','회원 활동 보관','store',lambda:service.members.event(payload['user_id'],
            payload.get('event_id') or work.request_id,payload['event_type'],[payload['item_id']] if item else []))
        return {'stored':True,'duplicate':not stored,'referenced_request_id':payload.get('request_id')}
    try:
        stored=await work.step("event","피처·보상·버전 원자 갱신","store",lambda:service.features.event(payload,item,work.request_id))
    except StateUnavailable:
        work.degraded.add("redis");raise GatewayError(503,"event_not_confirmed_saved",{"stored":False})
    return {"stored":True,"duplicate":not bool(stored),"referenced_request_id":payload.get("request_id")}


async def explain(service,payload,work):
    if any(k not in service.catalog.items for k in payload["item_ids"]):raise GatewayError(404,"item_not_found")
    items=[service.catalog.items[k] for k in payload["item_ids"]]
    saved=None
    if payload.get('result_request_id'):
        try:saved=await work.step('explanation_evidence','추천 설명 근거 조회','store',lambda:service.state.get(explanation_evidence.key(payload['user_id'],payload['result_request_id'])))
        except StateUnavailable:work.degraded.add('explanation_evidence')
    evidence=explanation_evidence.resolve(saved,service.catalog.version,payload['item_ids'])
    templates=[f"{r['name']}은(는) {r['category_l2']} 상품으로, 가격은 {r['price']:,}원입니다."[:MAX_EXPLANATION_LENGTH] for r in items]
    templates=[e['statement']+'.' if e else t for e,t in zip(evidence,templates)]
    prompt=(PROMPTS/"explain.txt").read_text(encoding="utf-8")+json.dumps({'contract':'verified-reason-v2',"items":[{"name":r['name'],"category":r['category_l2'],"price":r['price'],'verified_reason':e['statement'] if e else None} for r,e in zip(items,evidence)],"templates":templates},ensure_ascii=False)
    try:
        reasons=await work.step("A5","요청한 이유 다듬기","llm",lambda:ai_gateway.complete_list(prompt,len(items),MAX_EXPLANATION_LENGTH,
            lambda values:explanation_evidence.validate_sentences(values,items,evidence)),len(items),len)
        source="ai"
        policy=CURRENT.get()
        if policy and policy.records and policy.records[-1]["status"]=="cache":work.pipe.trace[-1]["source"]="cache"
    except (ai_gateway.AIUnavailable,ai_gateway.AIInvalidOutput):
        reasons=templates;source="template";work.pipe.trace[-1].update(source="fallback",status="fallback");work.degraded.add("ai_explanation")
    return {"item_ids":payload['item_ids'],"reasons":reasons,"reason_source":source,
            'reason_basis':['recommendation_evidence' if e else 'product_summary' for e in evidence],
            'evidence':evidence}
