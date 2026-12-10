"""Pure eligibility, anchor/complement selection and catalog supplementation."""
from common.colors import item_harmony
from search_engine.retrieval import category_match,color_match,recent_key
from api_gateway.outfit_scores import slot,item_score,RAW_FALLBACK
from api_gateway.outfit_season import active,assessment,priority,top_allowance,STRONG,SUITABLE
from api_gateway.outfit_completion import enabled as complete_enabled,role as garment_role
from api_gateway import outfit_top_requirement as top_requirement
from common.catalog_stages import allowed

POOL_MIN=3
POOL_FILL=15
ANCHOR_FALLBACK_COUNT=10
COMPLEMENT_MIN=6
SLOTS=('top','bottom','outer')
EXCLUDED_REASONS=frozenset(('bundle','category_mismatch'))

def eligible(item,params,modes,price_limit=None):
    if not allowed(item, 'outfit'):return False
    if not top_requirement.matches(item,params):return False
    if item.get('curation_status') not in ('approved','flagged'):return False
    if item.get('is_bundle') or EXCLUDED_REASONS.intersection(item.get('curation_reasons',[])):return False
    if item.get('purchase_unit',{}).get('outfit_eligible') is False:return False
    if item.get('outfit_eligibility',{}).get('eligible') is False:return False
    if complete_enabled(params) and garment_role(item)['base_layer_required']:return False
    if not 0<item['price']<=(params['budget'] if price_limit is None else price_limit):return False
    target=params.get('target_audience','all')
    if (modes['GENDER']=='filter' or params.get('preference_mode')=='style_v2') and target!='all' and item['gender'] not in (target,'unisex'):return False
    if modes['SEASON']=='filter' and params.get('season') and params['season'] not in item.get('season',[]):return False
    return True

def select_candidates(candidates,items,parsed,query,modes):
    unique={}
    for row in candidates:
        key=row.get('item_id',row.get('product_id'))
        if key in items and key not in unique:unique[key]={'item_id':key,'raw':float(row.get('score',0))}
    rows=sorted(unique.values(),key=lambda r:(-r['raw'],r['item_id']))
    if not query:return [dict(r,role='anchor') for r in rows]
    kind=lambda r:category_match(items[r['item_id']],parsed,modes)
    color=lambda r:color_match(items[r['item_id']],parsed,modes)
    anchors=[r for r in rows if kind(r) and color(r)] or [r for r in rows if kind(r)] or [r for r in rows if color(r)][:ANCHOR_FALLBACK_COUNT] or rows[:ANCHOR_FALLBACK_COUNT]
    ids={r['item_id'] for r in anchors};anchor_slots={slot(items[k]) for k in ids}
    other=[r for r in rows if r['item_id'] not in ids and slot(items[r['item_id']]) not in anchor_slots]
    def harmony(row):return any(item_harmony(items[row['item_id']],items[k],modes) for k in ids)
    matching=[r for r in other if harmony(r)]
    complements=matching if len(matching)>=COMPLEMENT_MIN else other
    complements.sort(key=lambda r:(-int(harmony(r)),-r['raw'],r['item_id']))
    return [dict(r,role='anchor') for r in anchors]+[dict(r,role='complement') for r in complements]

def make_pools(rows,items,params,parsed,modes,persona_fits=None,anchor=None,matrix=None):
    pools={s:[] for s in SLOTS};seen=set()
    for row in rows:
        key=row['item_id'];item=items[key]
        if anchor and slot(item)==slot(anchor):continue
        pools[slot(item)].append(dict(row));seen.add(key)
    supplements=sorted(items,key=lambda k:(-(persona_fits.get(k,0) if persona_fits else recent_key(items[k])),k))
    cap=params['budget']-(anchor['price'] if anchor else 0)
    for name,pool in pools.items():
        if anchor and name==slot(anchor):continue
        if name=='top' and top_requirement.active(params):continue
        if len(pool)>=POOL_MIN:continue
        for key in supplements:
            item=items[key]
            if key in seen or slot(item)!=name or not eligible(item,params,modes,cap):continue
            pool.append({'item_id':key,'raw':RAW_FALLBACK,'role':'supplement'});seen.add(key)
            if len(pool)>=POOL_FILL:break
    return supplement_season(pools,items,params,modes,persona_fits,anchor)

def supplement_season(pools,items,params,modes,persona_fits=None,anchor=None):
    if top_requirement.active(params):
        return top_requirement.supplement(pools,items,params,modes,eligible,persona_fits,anchor)
    if not active(params,modes) or (anchor and slot(anchor)=='top'):return pools
    cap=top_allowance(pools,items,params,anchor);excluded=set(params.get('_season_exclude',[]))
    pool=pools.setdefault('top',[])
    strong=sum(priority(items[r['item_id']],params,modes)==STRONG and items[r['item_id']]['price']<=cap
               and r['item_id'] not in excluded for r in pool)
    if strong>=POOL_MIN:return pools
    seen={r['item_id'] for r in pool}|excluded
    candidates=[k for k,i in items.items() if k not in seen and slot(i)=='top' and eligible(i,params,modes,cap)
                and priority(i,params,modes)>=SUITABLE]
    candidates.sort(key=lambda k:(-priority(items[k],params,modes),-(persona_fits or {}).get(k,0),items[k]['price'],k))
    for key in candidates[:POOL_FILL-strong]:
        pool.append({'item_id':key,'raw':RAW_FALLBACK,'role':'supplement'})
    return pools

def score_pools(pools,items,params,parsed,modes,anchor=None,matrix=None):
    max_raw=max((r['raw'] for pool in pools.values() for r in pool),default=0)
    for pool in pools.values():
        for row in pool:
            item=items[row['item_id']]
            row['item_score']=item_score(item,row['raw'],max_raw,row['role'],parsed,params,modes,anchor,matrix)
            if active(params,modes) and slot(item)=='top':row['season_suitability']=assessment(item,params['season'])
        pool.sort(key=lambda r:(-priority(items[r['item_id']],params,modes),-r['item_score'],r['item_id']))
    return pools
