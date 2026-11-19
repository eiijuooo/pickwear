"""O1 integration only; all outfit internal requests explicitly deny AI."""
import os
from time import perf_counter
from common.schema import ParsedQuery,RecommendRequest
from common.redis_state import StateUnavailable
from common.ai_policy import AIPolicy,request_policy
from common.ai_gateway import configuration
from rec_models.profile import prepare,persona_fit
from api_gateway.transport import DependencyUnavailable,VersionMismatch,SEARCH_TIMEOUT,REC_TIMEOUT
from api_gateway.service import GatewayError
from api_gateway.outfit import build_outfit_sets,swap_outfit,OutfitError
from api_gateway.outfit_pool import eligible,make_pools,score_pools

SEARCH_CANDIDATES=150
REC_CANDIDATES=50
ANCHOR_REC_CANDIDATES=100
CROSS_COUNT=20
POOL_TTL=600
MILLISECONDS=1000

async def internal(service,which,path,payload,work):
    start=perf_counter()
    try:
        result=await service.client.call(service.search_url if which=='search' else service.rec_url,path,payload,
            service.catalog.version,work.request_id,SEARCH_TIMEOUT if which=='search' else REC_TIMEOUT,
            ai_allowed=False,redis_unavailable='redis' in work.degraded)
        work.pipe.trace.append({'stage':'O1','name':path,'source':'store','status':'executed','ms':(perf_counter()-start)*MILLISECONDS,
            'in':len(payload.get('item_ids',[])) or 1,'out':len(result.get('results',result.get('recommendations',result.get('similarities',{})))),
            'ai_allowed':False,**result.get('internal_timing',{})})
        work.pipe.trace.extend({**t,'service':which} for t in result.get('trace',[]))
        work.degraded.update(d for d in result.get('degraded',[]) if d!='ai_embedding')
        return result
    except DependencyUnavailable as error:
        work.degraded.add(which)
        work.pipe.trace.append({'stage':'O1','name':path,'source':'fallback','status':'fallback','in':1,'out':0,
            'ms':(perf_counter()-start)*MILLISECONDS,'note':'catalog_version_mismatch' if isinstance(error,VersionMismatch) else 'cross_similarity_unavailable_empty_matrix' if path=='/cross-similarity' else 'dependency_unavailable','ai_allowed':False})
        raise

async def collect(service,params,features,work):
    parsed=ParsedQuery(raw=params.get('query','')).model_dump();candidates=[]
    if params.get('query'):
        try:
            result=await internal(service,'search','/search',{'query':params['query'],'top_k':SEARCH_CANDIDATES,
                'target_audience':None if params.get('target_audience','all')=='all' else params['target_audience']},work)
            candidates=result['results'];parsed=result['parsed_query']
        except DependencyUnavailable:pass
    if not params.get('query') or params.get('anchor_item_id') or not candidates:
        payload={'user_id':params['user_id'],'top_n':ANCHOR_REC_CANDIDATES if params.get('anchor_item_id') else REC_CANDIDATES,
            'recent_clicks':features['recent_clicks'],'session_interest':features['session_interest'],'persona_scores':features['persona_scores'],
            'target_audience':params.get('target_audience','all'),'record_impressions':False}
        try:result=await internal(service,'rec','/recommend',payload,work)
        except DependencyUnavailable:result=await work.step('O1','페르소나 대체 후보','fallback',lambda:service.fallback(payload))
        candidates+=result['recommendations']
    unique={}
    for row in candidates:unique.setdefault(row['item_id'],row)
    return list(unique.values()),parsed

async def cross(service,ids,work):
    valid=list(dict.fromkeys(k for k in ids if k in service.catalog.positions))[:CROSS_COUNT]
    if not valid:return {}
    try:return (await internal(service,'search','/cross-similarity',{'item_ids':valid},work))['similarities']
    except DependencyUnavailable:return {}

def fits_for(service,features):
    profile=prepare(RecommendRequest(user_id='outfit',persona_scores=features['persona_scores']),service.catalog.registry)
    return persona_fit(service.catalog,profile['ratios']) if profile['ratios'] else None

def harmony_weight():
    value=float(os.environ.get('OUTFIT_COLOR_HARMONY_LAMBDA') or configuration().get('OUTFIT_COLOR_HARMONY_LAMBDA') or 0)
    if not 0<=value<=1:raise ValueError('invalid_color_harmony_lambda')
    return value

async def budget_set(service,params,work):
    features,source=await service.features_for(params['user_id'],work)
    candidates,parsed=await collect(service,params,features,work)
    matrix=await cross(service,[r['item_id'] for r in candidates if eligible(service.catalog.items[r['item_id']],params,service.modes)],work)
    anchor=params.get('anchor_item_id')
    if anchor in service.catalog.positions:
        # 7.8 needs anchor similarity for every eligible candidate, including
        # supplemented items outside the top20 cross table. Reuse stored vectors.
        def anchor_matrix():
            values=service.catalog.matrix@service.catalog.matrix[service.catalog.positions[anchor]]
            matrix[anchor]={key:float(value) for key,value in zip(service.catalog.ids,values)}
        await work.step('O1','고정 상품 저장 벡터 유사도','index',anchor_matrix)
    try:
        result=await work.step('outfit_core','코디 순수 조합','rule',lambda:build_outfit_sets(service.catalog.items,candidates,params,parsed,
            service.modes,fits_for(service,features),matrix,harmony_weight()),len(candidates),lambda r:len(r['sets']))
    except OutfitError as error:raise GatewayError(400,str(error)) from None
    work.pipe.trace.extend(result.pop('trace'));pools=result.pop('_pools')
    snapshot={'catalog_version':service.catalog.version,'feature_version':features['feature_version'],'target_audience':params['target_audience'],
        'season':params.get('season'),'parsed_query':parsed,'pools':pools}
    try:await work.step('outfit_cache','슬롯 풀 저장','store',lambda:service.state.set('cache:outfit_pool:'+params['user_id'],snapshot,POOL_TTL))
    except StateUnavailable:work.degraded.add('redis');work.pipe.trace[-1].update(status='skipped',note='not_stored')
    return {**result,'persona_source':source,'ai':{'provider_calls':0,'count_source':'outfit_deny_policy'}}

async def swap(service,params,work):
    features,source=await service.features_for(params['user_id'],work);snapshot=None
    try:snapshot=await work.step('outfit_cache','슬롯 풀 조회','cache',lambda:service.state.get('cache:outfit_pool:'+params['user_id']))
    except StateUnavailable:work.degraded.add('redis');work.pipe.trace[-1].update(status='fallback')
    valid=snapshot and snapshot.get('catalog_version')==service.catalog.version and snapshot.get('feature_version')==features['feature_version'] and snapshot.get('target_audience')==params['target_audience'] and snapshot.get('season')==params.get('season')
    if valid:pools=snapshot['pools'];parsed=snapshot['parsed_query']
    else:
        candidates,parsed=await collect(service,params,features,work)
        rows=[{'item_id':r['item_id'],'raw':float(r.get('score',0)),'role':'anchor'} for r in candidates if eligible(service.catalog.items[r['item_id']],params,service.modes)]
        pools=await work.step('O3','슬롯 풀 재구성','rule',lambda:make_pools(rows,service.catalog.items,params,parsed,service.modes,fits_for(service,features)))
        pools=score_pools(pools,service.catalog.items,params,parsed,service.modes)
    matrix=await cross(service,params['item_ids']+[r['item_id'] for r in pools.get(params['swap_slot'],[])],work)
    try:result=await work.step('O5','슬롯 교체','rule',lambda:swap_outfit(service.catalog.items,pools,params,parsed,service.modes,matrix,harmony_weight()),len(pools.get(params['swap_slot'],[])),lambda r:len(r['alternatives']))
    except OutfitError as error:raise GatewayError(400,str(error)) from None
    return {**result,'ai':{'provider_calls':0,'count_source':'outfit_deny_policy'}}
