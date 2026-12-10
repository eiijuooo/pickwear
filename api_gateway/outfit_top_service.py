"""Condition-scoped swap pools. Preserve the original board snapshot and items."""
import copy
import hashlib
import json
from common.redis_state import StateUnavailable
from api_gateway.outfit_pool import eligible,make_pools,supplement_season
from api_gateway.outfit_scores import item_score,slot
from api_gateway.outfit_season import active,assessment,priority
from api_gateway import outfit_top_requirement as requirement

POOL_TTL=600


async def prepare_pool(service,pools,params,features,snapshot,work,parsed,fits):
    """An explicit condition change creates a separate pool, not a new outfit."""
    anchor=service.catalog.items.get(snapshot.get('anchor_item_id')) if snapshot else None
    kept=[service.catalog.items[k] for k in params['item_ids'] if slot(service.catalog.items[k])!='top']
    scoped={**params,'_top_cap':params['budget']-sum(i['price'] for i in kept),
            '_season_exclude':params['item_ids']+params.get('exclude_item_ids',[])}
    ctx={'catalog':service.catalog.version,'feature':features['feature_version'],'style':snapshot.get('style_context'),
        'outfit':params.get('outfit_request_id'),'selection':params['_outfit_policy_revision'],
        'top_policy':requirement.VERSION,'top_requirement':params.get('top_requirement'),
        'budget':params['budget'],'season':params.get('season'),'target':params['target_audience'],
        'items':params['item_ids'],'exclude':params.get('exclude_item_ids',[]),'modes':service.modes}
    digest=hashlib.sha256(json.dumps(ctx,sort_keys=True).encode()).hexdigest()
    key='cache:outfit_top_pool:'+params['user_id']+':'+digest
    cached=None;cache_unavailable=False
    try:cached=await work.step('O_top_cache','상의 조건별 풀 조회','cache',lambda:service.state.get(key))
    except StateUnavailable:
        work.degraded.add('redis');cache_unavailable=True
        work.pipe.trace[-1].update(status='fallback',note='cache_unavailable')
    from common.catalog_eligibility import blocked, cached_ids
    if cached and any(blocked(service.catalog, item, 'swap') for item in cached_ids(cached)):
        cached = None
        work.pipe.trace[-1]['note'] = 'catalog_eligibility_cache_bypass'
    if cached and cached.get('context')==ctx:
        work.pipe.trace[-1].update(status='hit',context_sha256=digest)
        return copy.deepcopy(cached['pools'])
    if not cache_unavailable:work.pipe.trace[-1].update(status='miss',context_sha256=digest)
    pools=copy.deepcopy(pools);items=service.catalog.items
    if snapshot.get('top_requirement') and not requirement.active(params):
        rows=[{'item_id':r['item_id'],'raw':float(r.get('score',0)),'role':'anchor'}
              for r in snapshot.get('source_candidates',[]) if r['item_id'] in items and eligible(items[r['item_id']],scoped,service.modes)]
        rebuilt=make_pools(rows,items,scoped,parsed,service.modes,fits,anchor)
        pools['top']=rebuilt['top']
    supplement_season(pools,items,scoped,service.modes,fits,anchor)
    maximum=max((r['raw'] for p in pools.values() for r in p),default=0)
    matrix={}
    if anchor and anchor['item_id'] in service.catalog.positions:
        values=service.catalog.matrix@service.catalog.matrix[service.catalog.positions[anchor['item_id']]]
        matrix[anchor['item_id']]=dict(zip(service.catalog.ids,map(float,values)))
    for row in pools['top']:
        item=items[row['item_id']]
        row['item_score']=item_score(item,row['raw'],maximum,row['role'],parsed,params,service.modes,anchor,matrix)
        if active(params,service.modes):row['season_suitability']=assessment(item,params['season'])
    pools['top'].sort(key=lambda r:(-priority(items[r['item_id']],params,service.modes),-r['item_score'],r['item_id']))
    try:await work.step('O_top_cache','상의 조건별 풀 저장','store',lambda:service.state.set(key,{'context':ctx,'pools':pools},POOL_TTL))
    except StateUnavailable:
        work.degraded.add('redis');work.pipe.trace[-1].update(status='skipped',note='not_stored')
    work.pipe.trace.append({'stage':'O_top_pool','source':'rule','status':'executed','policy_version':requirement.VERSION,
        'requested':params.get('top_requirement'),'top_budget_limit':scoped['_top_cap'],'out':len(pools['top']),
        'context_sha256':digest,'original_snapshot_preserved':True})
    return pools
