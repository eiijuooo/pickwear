"""Explicit registered top attributes; never infer thinness or relax silently."""
from api_gateway.outfit_scores import slot,RAW_FALLBACK
from api_gateway.outfit_season import top_allowance

VERSION='registered-thin-long-v1'
REQUIREMENT='thin_long_sleeve'
MAX_SUPPLEMENTS=15


def active(params):return params.get('top_requirement')==REQUIREMENT


def matches(item,params):
    return not active(params) or slot(item)!='top' or (item.get('sleeve')=='long' and item.get('thickness')=='thin')


def budget_cap(pools,items,params,modes,eligible,anchor=None):
    cap=top_allowance(pools,items,params,anchor)
    if '_top_cap' in params or params.get('include_outer','auto')!='auto' or anchor and slot(anchor)=='outer':return cap
    # Only a NEW auto-outer outfit may omit the outer. A replacement always
    # passes _top_cap, so its current outer/other slots are never dropped.
    if any(slot(i)=='top' and matches(i,params) and eligible(i,params,modes,cap) for i in items.values()):return cap
    return top_allowance(pools,items,{**params,'include_outer':'no'},anchor)


def supplement(pools,items,params,modes,eligible,fits=None,anchor=None):
    if not active(params) or anchor and slot(anchor)=='top':return pools
    cap=budget_cap(pools,items,params,modes,eligible,anchor)
    excluded=set(params.get('_season_exclude',[]))
    pool=[r for r in pools.get('top',[]) if r['item_id'] not in excluded and
          matches(items[r['item_id']],params) and eligible(items[r['item_id']],params,modes,cap)]
    pools['top']=pool
    if params.get('_top_supplement',True) is False:return pools
    seen={r['item_id'] for r in pool}|excluded
    candidates=[k for k,i in items.items() if k not in seen and slot(i)=='top' and matches(i,params)
                and eligible(i,params,modes,cap)]
    candidates.sort(key=lambda k:(-(fits or {}).get(k,0),items[k]['price'],k))
    for key in candidates[:MAX_SUPPLEMENTS]:
        pool.append({'item_id':key,'raw':RAW_FALLBACK,'role':'supplement','top_requirement_source':'registered_catalog_supplement'})
    return pools


def context(items,pools,params,modes,eligible,anchor=None):
    if not active(params):return None
    cap=budget_cap(pools,items,params,modes,eligible,anchor);excluded=set(params.get('_season_exclude',[]))
    eligible_items=[i for k,i in items.items() if k not in excluded and slot(i)=='top' and matches(i,params)
                    and eligible(i,params,modes,float('inf'))]
    available=[i for i in eligible_items if i['price']<=cap]
    pool=[r for r in pools.get('top',[]) if r['item_id'] not in excluded and matches(items[r['item_id']],params)
          and eligible(items[r['item_id']],params,modes,cap)]
    status='available' if pool else 'budget' if eligible_items and not available else 'not_in_pool' if available else 'no_registered_match'
    if anchor and slot(anchor)=='top' and not matches(anchor,params):status='fixed_top_conflict'
    return {'requested':REQUIREMENT,'policy_version':VERSION,'slot':'top','status':status,'candidate_count':len(pool),
        'catalog_match_count':len(available),'top_budget_limit':cap,'supplemented_count':sum('top_requirement_source' in r for r in pool),
        'minimum_budget':params['budget']-cap+min(i['price'] for i in eligible_items) if eligible_items and not available else None,
        'required_attributes':{'sleeve':'long','thickness':'thin'},'scope':'registered attributes, not warmth or wearing suitability',
        'season_precedence':'explicit_top_requirement_before_general_season_preference','conditions_relaxed':False}
