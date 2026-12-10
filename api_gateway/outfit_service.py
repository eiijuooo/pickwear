"""O1 integration only; all outfit internal requests explicitly deny AI."""
import os
import copy
from time import perf_counter
from common.schema import ParsedQuery,RecommendRequest
from common.style_policy import MODE
from api_gateway import style_profiles, outfit_swap_style, outfit_swap_pool
from common.redis_state import StateUnavailable
from common.ai_policy import AIPolicy,request_policy
from common.ai_gateway import configuration
from rec_models.profile import prepare,persona_fit
from api_gateway.transport import DependencyUnavailable,VersionMismatch,SEARCH_TIMEOUT,REC_TIMEOUT
from api_gateway.service import GatewayError
from api_gateway.outfit import build_outfit_sets,swap_outfit,OutfitError
from api_gateway.outfit_pool import eligible,make_pools,score_pools,supplement_season
from api_gateway.outfit_scores import item_score,slot
from api_gateway.outfit_season import active,assessment,priority,POLICY_VERSION
from api_gateway.outfit_completion import POLICY_VERSION as COMPLETION_POLICY,LEGACY_VERSION
from api_gateway.outfit_style_selection import VERSION as STYLE_SELECTION_POLICY,REVISION as STYLE_SELECTION_REVISION
from api_gateway import outfit_top_requirement as top_requirement
from api_gateway.outfit_top_service import prepare_pool as prepare_top_pool

SEARCH_CANDIDATES=150
REC_CANDIDATES=50
ANCHOR_REC_CANDIDATES=100
CROSS_COUNT=20
POOL_TTL=600
MILLISECONDS=1000

def selection_policy():
    value=os.environ.get('OUTFIT_SELECTION_POLICY')
    return value if value in (COMPLETION_POLICY,STYLE_SELECTION_POLICY) else LEGACY_VERSION

def policy_params(params):
    policy=selection_policy()
    return {**params,'_outfit_policy':policy,'_outfit_policy_revision':STYLE_SELECTION_REVISION if policy==STYLE_SELECTION_POLICY else policy}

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
                'target_audience':None if params.get('target_audience','all')=='all' else params['target_audience'],
                'preference_mode':params.get('preference_mode','legacy')},work)
            candidates=result['results'];parsed=result['parsed_query']
        except DependencyUnavailable:pass
    if not params.get('query') or params.get('anchor_item_id') or not candidates:
        payload={'user_id':params['user_id'],'top_n':ANCHOR_REC_CANDIDATES if params.get('anchor_item_id') else REC_CANDIDATES,
            'recent_clicks':features['recent_clicks'],'session_interest':features['session_interest'],'persona_scores':features['persona_scores'],
            'target_audience':params.get('target_audience','all'),'record_impressions':False}
        if params.get('preference_mode')==MODE:
            payload.update({k:params[k] for k in ('preference_mode','style_ids','policy_version','label_version')})
        try:result=await internal(service,'rec','/recommend',payload,work)
        except DependencyUnavailable:result=await work.step('O1','페르소나 대체 후보','fallback',lambda:service.fallback(payload))
        recommendations=result['recommendations']
        if params.get('preference_mode')==MODE:
            # Style is added once in item_score; do not count the rec bonus again.
            recommendations=[{**r,'score':r.get('style_base_score',r['score'])} for r in recommendations]
        candidates+=recommendations
    unique={}
    for row in candidates:unique.setdefault(row['item_id'],row)
    return list(unique.values()),parsed

async def cross(service,ids,work):
    valid=list(dict.fromkeys(k for k in ids if k in service.catalog.positions))[:CROSS_COUNT]
    if not valid:return {}
    try:return (await internal(service,'search','/cross-similarity',{'item_ids':valid},work))['similarities']
    except DependencyUnavailable:return {}

def fits_for(service,features):
    if features['preferences'].get('preference_mode')==MODE:
        return {k:service.styles.evidence(k,features['preferences']['style_ids'])['support'] for k in service.catalog.items}
    profile=prepare(RecommendRequest(user_id='outfit',persona_scores=features['persona_scores']),service.catalog.registry)
    return persona_fit(service.catalog,profile['ratios']) if profile['ratios'] else None

def harmony_weight():
    value=float(os.environ.get('OUTFIT_COLOR_HARMONY_LAMBDA') or configuration().get('OUTFIT_COLOR_HARMONY_LAMBDA') or 0)
    if not 0<=value<=1:raise ValueError('invalid_color_harmony_lambda')
    return value

async def budget_set(service,params,work):
    from common.catalog_eligibility import blocked
    removal = blocked(service.catalog, params.get('anchor_item_id'), 'anchor')
    if removal:
        raise GatewayError(409, 'catalog_item_ineligible', {'item_eligibility': removal, 'reselect_required': True})
    params=policy_params(params)
    features,source=await service.features_for(params['user_id'],work)
    params=style_profiles.guard(service,params,features)
    if source==MODE:params['_style_bonus']={k:service.styles.bonus*v for k,v in fits_for(service,features).items()}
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
        'season':params.get('season'),'budget':params['budget'],'anchor_item_id':anchor,
        'include_outer':params.get('include_outer','auto'),
        'season_policy_version':POLICY_VERSION,'outfit_policy_version':params['_outfit_policy'],
        'outfit_policy_revision':params['_outfit_policy_revision'],'swap_policy_version':outfit_swap_style.VERSION,'top_requirement':params.get('top_requirement'),
        'top_requirement_policy_version':top_requirement.VERSION,'source_candidates':candidates,'parsed_query':parsed,'pools':pools,
        'style_context':service.styles.context(features['preferences'],features['feature_version']) if source==MODE else None}
    cache_key='cache:outfit_pool:'+params['user_id']+(':'+work.request_id if source==MODE else '')
    try:await work.step('outfit_cache','슬롯 풀 저장','store',lambda:service.state.set(cache_key,snapshot,POOL_TTL))
    except StateUnavailable:work.degraded.add('redis');work.pipe.trace[-1].update(status='skipped',note='not_stored')
    if source==MODE:
        result['applied_style']=service.styles.context(features['preferences'],features['feature_version'])
        for row in [r for rows in result.get('sets',[]) for r in rows]+result.get('alternatives',[]):
            row['style_evidence']=service.styles.evidence(row['item_id'],params['style_ids'])
    return {**result,'swap_policy_version':outfit_swap_style.VERSION,'persona_source':source,'applied_persona_scores':features['persona_scores'],
            'feature_version':features['feature_version'],'ai':{'provider_calls':0,'count_source':'outfit_deny_policy'}}

async def swap(service,params,work):
    from common.catalog_eligibility import blocked, cached_ids
    removed = [blocked(service.catalog, key, 'swap') for key in params['item_ids'] if blocked(service.catalog, key, 'swap')]
    if removed:
        raise GatewayError(409, 'catalog_item_ineligible', {'item_eligibility': removed, 'reselect_required': True})
    params=policy_params(params)
    features,source=await service.features_for(params['user_id'],work);snapshot=None
    params=style_profiles.guard(service,params,features,swap=True)
    if source==MODE:params['_style_bonus']={k:service.styles.bonus*v for k,v in fits_for(service,features).items()}
    if source==MODE and not params.get('outfit_request_id'):raise GatewayError(409,'style_outfit_context_required')
    cache_key='cache:outfit_pool:'+params['user_id']+(':'+params['outfit_request_id'] if source==MODE else '')
    try:snapshot=await work.step('outfit_cache','슬롯 풀 조회','cache',lambda:service.state.get(cache_key))
    except StateUnavailable:work.degraded.add('redis');work.pipe.trace[-1].update(status='fallback')
    if snapshot and any(blocked(service.catalog, key, 'swap') for key in cached_ids(snapshot.get('pools', {}))):
        snapshot = None
    valid=snapshot and snapshot.get('catalog_version')==service.catalog.version and snapshot.get('feature_version')==features['feature_version'] and snapshot.get('target_audience')==params['target_audience'] and snapshot.get('season')==params.get('season')
    valid=valid and snapshot.get('budget')==params['budget'] and (not snapshot.get('anchor_item_id') or snapshot['anchor_item_id'] in params['item_ids'])
    valid=valid and (not active(params,service.modes) or snapshot.get('season_policy_version')==POLICY_VERSION)
    valid=valid and snapshot.get('outfit_policy_version',LEGACY_VERSION)==params['_outfit_policy']
    valid=valid and snapshot.get('outfit_policy_revision',snapshot.get('outfit_policy_version',LEGACY_VERSION))==params['_outfit_policy_revision']
    valid=valid and snapshot.get('swap_policy_version')==outfit_swap_style.VERSION
    valid=valid and snapshot.get('top_requirement_policy_version',top_requirement.VERSION)==top_requirement.VERSION
    if source==MODE and snapshot and snapshot.get('style_context')!=service.styles.context(features['preferences'],features['feature_version']):valid=False
    work.pipe.trace.append({'stage':'outfit_pool_context','source':'cache','status':'hit' if valid else 'miss',
                            'season':params.get('season'),'budget':params['budget'],'policy_version':POLICY_VERSION})
    if source==MODE and snapshot and snapshot.get('anchor_item_id'):
        anchor=service.catalog.items.get(snapshot['anchor_item_id'])
        if anchor is None:raise GatewayError(409,'style_outfit_context_expired')
        if slot(anchor)==params['swap_slot']:raise GatewayError(409,'anchor_swap_forbidden')
    if source==MODE and not valid:raise GatewayError(409,'style_outfit_context_expired')
    scoped=dict(params)
    if (active(params,service.modes) or top_requirement.active(params)) and params['swap_slot']=='top':
        kept=[service.catalog.items[k] for k in params['item_ids'] if k in service.catalog.items and slot(service.catalog.items[k])!='top']
        scoped.update(_top_cap=params['budget']-sum(i['price'] for i in kept),
                      _season_exclude=params['item_ids']+params.get('exclude_item_ids',[]))
    if valid:pools=copy.deepcopy(snapshot['pools']);parsed=snapshot['parsed_query']
    else:
        candidates,parsed=await collect(service,params,features,work)
        rows=[{'item_id':r['item_id'],'raw':float(r.get('score',0)),'role':'anchor'} for r in candidates if eligible(service.catalog.items[r['item_id']],params,service.modes)]
        pools=await work.step('O3','슬롯 풀 재구성','rule',lambda:make_pools(rows,service.catalog.items,scoped,parsed,service.modes,fits_for(service,features)))
        pools=score_pools(pools,service.catalog.items,params,parsed,service.modes)
    explicit_pool=params['swap_slot']=='top' and (top_requirement.active(params) or bool((snapshot or {}).get('top_requirement')))
    if explicit_pool:
        pools=await prepare_top_pool(service,pools,params,features,snapshot or {},work,parsed,fits_for(service,features))
    if not explicit_pool and active(params,service.modes) and params['swap_slot']=='top':
        def seasonal_pool():
            items=service.catalog.items;anchor=items.get(snapshot.get('anchor_item_id')) if valid else None
            old={r['item_id'] for pool in pools.values() for r in pool}
            supplement_season(pools,items,scoped,service.modes,fits_for(service,features),anchor)
            maximum=max((r['raw'] for pool in pools.values() for r in pool),default=0)
            anchor_matrix={}
            if anchor and anchor['item_id'] in service.catalog.positions:
                values=service.catalog.matrix@service.catalog.matrix[service.catalog.positions[anchor['item_id']]]
                anchor_matrix[anchor['item_id']]=dict(zip(service.catalog.ids,map(float,values)))
            for row in pools['top']:
                item=items[row['item_id']]
                if row['item_id'] not in old:
                    row['item_score']=item_score(item,row['raw'],maximum,row['role'],parsed,params,service.modes,anchor,anchor_matrix)
                row['season_suitability']=assessment(item,params['season'])
            pools['top'].sort(key=lambda r:(-priority(items[r['item_id']],params,service.modes),-r['item_score'],r['item_id']))
            return pools
        pools=await work.step('O_season_pool','남은 예산의 계절 상의 보충','rule',seasonal_pool,out=lambda p:len(p['top']))
    pools,style_pool=await work.step('O_style_swap_pool','선택 스타일 교체 후보 확인','rule',
        lambda:outfit_swap_pool.supplement(service,pools,params,parsed,snapshot or {}))
    work.pipe.trace[-1].update(style_pool)
    matrix=await cross(service,params['item_ids']+[r['item_id'] for r in pools.get(params['swap_slot'],[])],work)
    try:result=await work.step('O5','슬롯 교체','rule',lambda:swap_outfit(service.catalog.items,pools,params,parsed,service.modes,matrix,harmony_weight()),len(pools.get(params['swap_slot'],[])),lambda r:len(r['alternatives']))
    except OutfitError as error:raise GatewayError(400,str(error)) from None
    if source==MODE:
        result['applied_style']=service.styles.context(features['preferences'],features['feature_version'])
        for row in [r for rows in result.get('sets',[]) for r in rows]+result.get('alternatives',[]):
            row['style_evidence']=service.styles.evidence(row['item_id'],params['style_ids'])
            if params.get('style_ids'):row['swap_style_kind']=outfit_swap_style.candidate_kind(row['style_evidence'])
    return {**result,'swap_policy_version':outfit_swap_style.VERSION,'outfit_policy_version':params['_outfit_policy'],'outfit_policy_revision':params['_outfit_policy_revision'],
            'top_requirement':params.get('top_requirement'),'top_requirement_policy_version':top_requirement.VERSION,
            'persona_source':source,'applied_persona_scores':features['persona_scores'],
            'feature_version':features['feature_version'],'ai':{'provider_calls':0,'count_source':'outfit_deny_policy'}}
