"""Opt-in base-layer completeness and best-first selection; unchanged item/set formulas."""
from collections import Counter
from itertools import product
from math import prod
from time import perf_counter
from api_gateway import outfit_style_selection as style_choice
from api_gateway import outfit_top_requirement as top_requirement
from api_gateway.outfit_scores import slot,season_overlap,set_components
from api_gateway.outfit_season import priority,set_priority
from api_gateway.outfit_observations import observation,VERSION as OBSERVATION_VERSION

POLICY_VERSION='complete-first-v1'
LEGACY_VERSION='greedy-diversity-v1'
BASE_SLOTS=('top','bottom')
KNIT_WORDS=('니트','스웨터','knit','sweater')
VEST_TYPES=frozenset(('베스트','니트 베스트','스웨터 베스트'))
DIVERSITY_PENALTY=.10


def enabled(params):return params.get('_outfit_policy') in (POLICY_VERSION,style_choice.VERSION)


def role(item):
    """Conservative registered garment role, not a vision/comfort assessment.

    Registered knit-vest attributes alone cannot establish a missing layer.
    Bound observations must also show an open neckline and separate inner.
    Unobserved/high-neck vests and cardigans are not automatically rejected.
    """
    name=str(item.get('name','')).lower()
    vest=item.get('sub_category_raw') in VEST_TYPES or item.get('category_l2') in VEST_TYPES
    evidence=observation(item)
    needs=(item.get('category_l1')=='top' and vest and item.get('sleeve')=='sleeveless'
           and any(word in name for word in KNIT_WORDS) and evidence is not None
           and evidence.get('separate_inner')=='present' and evidence.get('low_open_neck')=='present')
    return {'role':'layer_top' if needs else 'not_individually_assessed',
        'base_layer_required':needs,'basis':'bound_separate_inner_open_neck_knit_vest' if needs else 'no_confirmed_layer_requirement',
        'observation_version':OBSERVATION_VERSION,'image_sha256':evidence.get('image_sha256') if evidence else None,
        'observed_inner_is_included':False,'policy_version':POLICY_VERSION}


def context(items,params,sets,reason=None,selection=None):
    anchor=items.get(params.get('anchor_item_id'))
    return {'policy_version':params.get('_outfit_policy',POLICY_VERSION),
        'policy_revision':params.get('_outfit_policy_revision',params.get('_outfit_policy',POLICY_VERSION)),'required_slots':list(BASE_SLOTS),
        'status':reason or ('selection_limit_reached' if (selection or {}).get('limit_reached') else 'base_slots_present' if sets else 'no_complete_base'),
        'anchor_requires_inner':bool(anchor and role(anchor)['base_layer_required']),
        'external_owned_clothes_assumed':False,'wearing_suitability_verified':False,
        'anchor_name':anchor.get('name') if anchor else None,
        'can_omit_outer':bool((selection or {}).get('without_outer_available')),
        'selection':selection or {},'scope':'registered garment role and displayed purchase slots; not outfit wearing approval'}


def choose(items,pools,params,parsed,modes,matrix,harmony,slots,anchor=None):
    """Evaluate available complete combinations, then diversify only later choices.

    Existing raw set scores are never changed. The diversity adjustment is a
    separate selection criterion. V1 uses the highest-scoring first complete
    set; opt-in V2 may prefer direct style evidence within an explicit loss
    bound while preserving the seasonal tier and registered conflict slots.
    """
    anchor_id=anchor['item_id'] if anchor else None
    desired=tuple(slots);diagnostic={'candidate_combinations':0,'valid_combinations':0,'outer_omitted':False}
    bounded=style_choice.active(params) or top_requirement.active(params);started=perf_counter()
    class SelectionLimit(Exception):pass
    def clock():
        if bounded and perf_counter()-started>style_choice.MAX_SELECTION_SECONDS:
            diagnostic['limit_reached']='calculation_time';raise SelectionLimit()
    if bounded:diagnostic.update(max_combinations=style_choice.MAX_COMBINATIONS,max_selection_seconds=style_choice.MAX_SELECTION_SECONDS,
        pool_sizes={s:len(p) for s,p in pools.items()},scope='current_candidate_pools_not_whole_catalog')

    def combinations_for(names):
        options=[pools.get(name,[]) for name in names]
        if any(not p for p in options):return []
        if bounded and prod(map(len,options))+diagnostic['candidate_combinations']>style_choice.MAX_COMBINATIONS:
            diagnostic['limit_reached']='combination_count';raise SelectionLimit()
        valid=[]
        for combination in product(*options):
            diagnostic['candidate_combinations']+=1
            if diagnostic['candidate_combinations']%style_choice.CLOCK_CHECK_EVERY==0:clock()
            ids=[r['item_id'] for r in combination]
            if len(set(ids))!=len(ids):continue
            if anchor_id and anchor_id not in ids:continue
            if sum(items[k]['price'] for k in ids)>params['budget']:continue
            first=anchor or items[ids[0]]
            if modes['SEASON']=='filter' and any(not season_overlap(first,items[k]) for k in ids):continue
            parts=set_components(combination,items,params['budget'],parsed,modes,matrix,harmony)
            valid.append({'rows':list(combination),'parts':parts,'season':set_priority(combination,items,params,modes),
                          'ids':tuple(ids)})
        return valid

    try:
        valid=combinations_for(desired)
        if not valid and 'outer' in desired and not (anchor and slot(anchor)=='outer'):
            without_outer=combinations_for(BASE_SLOTS)
            diagnostic['without_outer_available']=bool(without_outer)
            if params.get('include_outer','auto')=='auto':
                desired=BASE_SLOTS;valid=without_outer;diagnostic['outer_omitted']=bool(valid)
        clock()
    except SelectionLimit:return [],diagnostic
    diagnostic['valid_combinations']=len(valid)
    if not valid:return [],diagnostic
    valid.sort(key=lambda c:(-c['season'],-c['parts']['set_score'],c['ids']))
    diagnostic['best_before_diversity']={'ids':list(valid[0]['ids']),**valid[0]['parts']}
    used=set();categories=Counter();selected=[];decisions=[]
    for index in range(params.get('set_count',3)):
        try:clock()
        except SelectionLimit:return [],diagnostic
        available=[c for c in valid if not ((set(c['ids'])-{anchor_id})&used)]
        if not available:break
        def penalty(c):
            changing=[items[k]['category_l2'] for k in c['ids'] if k!=anchor_id]
            return DIVERSITY_PENALTY*sum(categories[k] for k in changing)/max(1,len(changing))
        chosen=min(available,key=lambda c:(-c['season'],-(c['parts']['set_score']-penalty(c)),c['ids']))
        if style_choice.active(params) and index==0:
            chosen,diagnostic['style_selection']=style_choice.prefer(available,chosen,items,params)
        decisions.append({'position':index+1,'ids':list(chosen['ids']),'set_score':chosen['parts']['set_score'],
            'selection_diversity_penalty':penalty(chosen),'available_complete_combinations':len(available)})
        selected.append([dict(r) for r in chosen['rows']])
        for key in chosen['ids']:
            if key!=anchor_id:used.add(key);categories[items[key]['category_l2']]+=1
    diagnostic['choices']=decisions
    try:clock()
    except SelectionLimit:return [],diagnostic
    return selected,diagnostic
