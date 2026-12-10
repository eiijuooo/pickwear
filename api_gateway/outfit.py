"""SPEC O2-O6 pure outfit builder. Inputs are snapshots, not service objects."""
from collections import Counter
from common.pipeline import Pipeline
from common.schema import ParsedQuery
from search_engine.config import DEFAULT_MODES
from api_gateway.outfit_pool import eligible,select_candidates,make_pools,score_pools
from api_gateway.outfit_scores import slot,season_overlap,set_components,item_score,RAW_FALLBACK
from api_gateway.outfit_season import active,priority,set_priority,guidance
from api_gateway import outfit_completion as completion
from api_gateway.outfit_style_selection import prefer_swap
from api_gateway.outfit_swap_style import order as order_swap
from api_gateway.outfit_item_context import item_context
from api_gateway import outfit_top_requirement as top_requirement

TEMPLATES={'with_outer':('top','bottom','outer'),'no_outer':('top','bottom')}
DIVERSITY_PENALTY=.10
MIN_SET_ITEMS=2

class OutfitError(ValueError):
    def __init__(self,message):super().__init__(message)

def template_for(params,anchor=None):
    outer=params.get('include_outer','auto')
    with_outer=(anchor is not None and slot(anchor)=='outer') or outer=='yes' or (outer=='auto' and params.get('season')!='summer')
    return 'with_outer' if with_outer else 'no_outer'

def public_item(item,row,components,locked=False,season=None):
    public={k:v for k,v in item.items() if k not in ('search_text','source_image_url')}
    return {**public,**components,**item_context(item,season),'product_id':item['item_id'],'slot':slot(item),'item_score':row['item_score'],
        **({'outfit_role':row['outfit_role']} if 'outfit_role' in row else {}),
        **({'season_suitability':row['season_suitability']} if 'season_suitability' in row else {}),
        'locked':locked,'image_url':f"/api/images/{item['item_id']}?size=thumb"}

def build_outfit_sets(items,candidates,params,parsed=None,modes=None,persona_fits=None,similarities=None,harmony_lambda=0):
    modes=modes or DEFAULT_MODES;matrix=similarities or {};parsed=parsed or ParsedQuery(raw='').model_dump();pipe=Pipeline()
    anchor_id=params.get('anchor_item_id');anchor=items.get(anchor_id) if anchor_id else None
    if anchor and not top_requirement.matches(anchor,params):
        return {'budget':params['budget'],'template':template_for(params,anchor),'parsed_query':parsed,'sets':[],
            'trace':pipe.trace,'set_count':0,'_pools':{},
            'top_requirement_context':top_requirement.context(items,{},params,modes,eligible,anchor),
            'outfit_context':completion.context(items,params,[],'fixed_top_requirement_conflict')}
    if completion.enabled(params) and anchor and completion.role(anchor)['base_layer_required']:
        if not eligible(anchor,{**params,'_outfit_policy':completion.LEGACY_VERSION},modes,float('inf')):raise OutfitError('invalid_anchor_item')
        return {'budget':params['budget'],'template':template_for(params,anchor),'parsed_query':parsed,'sets':[],
            'trace':pipe.trace,'set_count':0,'_pools':{},
            'outfit_context':completion.context(items,params,[],'fixed_top_needs_unprovided_inner')}
    if anchor_id and (anchor is None or not eligible(anchor,params,modes,float('inf'))):raise OutfitError('invalid_anchor_item')
    template=template_for(params,anchor);slots=TEMPLATES[template]
    base={'budget':params['budget'],'template':template,'parsed_query':parsed,'sets':[],'trace':pipe.trace}
    if top_requirement.active(params):base['top_requirement_context']=top_requirement.context(items,{},params,modes,eligible,anchor)
    if anchor:
        minimum=anchor['price']
        for name in slots:
            if name==slot(anchor):continue
            if completion.enabled(params) and name=='outer' and params.get('include_outer','auto')=='auto':continue
            prices=[i['price'] for i in items.values() if slot(i)==name and eligible(i,params,modes,float('inf')) and
                    (modes['SEASON']!='filter' or season_overlap(i,anchor))]
            if not prices:
                if completion.enabled(params):return {**base,'set_count':0,'_pools':{},'outfit_context':completion.context(items,params,[],'required_slot_unavailable')}
                raise OutfitError('예산 내 추천 가능한 상품이 부족합니다')
            minimum+=min(prices)
        if minimum>params['budget']:
            pipe.skip('O2','고정 상품 예산 확인',1,'budget_shortfall')
            return {**base,'set_count':0,'budget_shortfall':{'anchor_price':anchor['price'],'min_required':minimum},'_pools':{}}
    def filter_rows():
        rows=select_candidates(candidates,items,parsed,params.get('query',''),modes)
        cap=params['budget']-(anchor['price'] if anchor else 0)
        return [r for r in rows if eligible(items[r['item_id']],params,modes,cap) and (not anchor or slot(items[r['item_id']])!=slot(anchor))]
    rows=pipe.step('O2','조건 적용',len(candidates),'rule',filter_rows,len)
    # A small O1 sample can miss affordable seasonal tops in the published
    # catalog. For an explicitly seasonal fixed outfit, let O3 try them first.
    if len(rows)+(1 if anchor else 0)<MIN_SET_ITEMS and not (anchor and active(params,modes)) and not completion.enabled(params):
        raise OutfitError('예산 내 추천 가능한 상품이 부족합니다')
    def prepare_pools():
        values=make_pools(rows,items,params,parsed,modes,persona_fits,anchor,matrix)
        if anchor:
            raw=next((float(r.get('score',0)) for r in candidates if r.get('item_id')==anchor_id),RAW_FALLBACK)
            values[slot(anchor)]=[{'item_id':anchor_id,'raw':raw,'role':'anchor'}]
        return values
    pools=pipe.step('O3','슬롯 분류와 보충',len(rows),'rule',prepare_pools,lambda p:sum(map(len,p.values())))
    pipe.step('O4','상품 점수',sum(map(len,pools.values())),'rule',lambda:score_pools(pools,items,params,parsed,modes,anchor,matrix),lambda p:sum(map(len,p.values())))
    def assemble():
        used=set();categories=Counter();sets=[]
        anchor_row=None
        if anchor:
            anchor_row=dict(pools[slot(anchor)][0])
        for _ in range(params.get('set_count',3)):
            selected=[dict(anchor_row)] if anchor_row else [];cost=anchor['price'] if anchor else 0
            for index,name in enumerate(slots):
                if anchor and name==slot(anchor):continue
                ordered=sorted(pools[name],key=lambda r:(-priority(items[r['item_id']],params,modes),-(r['item_score']-DIVERSITY_PENALTY*categories[items[r['item_id']]['category_l2']]),r['item_id']))
                for row in ordered:
                    key=row['item_id'];item=items[key]
                    if key in used:continue
                    first=items[selected[0]['item_id']] if selected else item
                    if modes['SEASON']=='filter' and selected and not season_overlap(first,item):continue
                    reserve=0
                    for later in slots[index+1:]:
                        if anchor and later==slot(anchor):continue
                        costs=[items[r['item_id']]['price'] for r in pools[later] if r['item_id'] not in used]
                        reserve+=min(costs) if costs else 0
                    if cost+item['price']+reserve>params['budget']:continue
                    selected.append(dict(row));cost+=item['price'];break
            if len(selected)<MIN_SET_ITEMS:break
            selected.sort(key=lambda r:slots.index(slot(items[r['item_id']])))
            sets.append(selected)
            for row in selected:
                if row['item_id']!=anchor_id:used.add(row['item_id'])
                categories[items[row['item_id']]['category_l2']]+=1
        return sets
    selection={}
    if completion.enabled(params):
        for pool in pools.values():
            for row in pool:row['outfit_role']=completion.role(items[row['item_id']])
        sets,selection=pipe.step('O5','완결된 첫 안과 후속 다양화',sum(map(len,pools.values())),'rule',
            lambda:completion.choose(items,pools,params,parsed,modes,matrix,harmony_lambda,slots,anchor),lambda v:sum(map(len,v[0])))
        pipe.trace.append({'stage':'O_selection','source':'rule','status':'fallback' if selection.get('limit_reached') else 'executed','policy_version':params['_outfit_policy'],**selection})
    else:sets=pipe.step('O5','예산 예약 조합',sum(map(len,pools.values())),'rule',assemble,lambda values:sum(map(len,values)))
    def score_sets():
        result=[]
        for rows in sets:
            parts=set_components(rows,items,params['budget'],parsed,modes,matrix,harmony_lambda)
            result.append([public_item(items[row['item_id']],row,parts,row['item_id']==anchor_id,params.get('season')) for row in rows])
        return result if completion.enabled(params) else sorted(result,key=lambda rows:(-set_priority(rows,items,params,modes),-rows[0]['set_score'],tuple(r['item_id'] for r in rows)))
    result=pipe.step('O6','세트 점수',len(sets),'rule',score_sets,len)
    context=guidance(items,pools,params,modes,eligible,anchor,result)
    if context:pipe.trace.append({'stage':'O_season','name':'상의 계절 우선순위','source':'rule','status':'executed',**context})
    explicit=top_requirement.context(items,pools,params,modes,eligible,anchor)
    if explicit:pipe.trace.append({'stage':'O_top_requirement','source':'rule','status':'executed',**explicit})
    return {**base,'sets':result,'set_count':len(result),'_pools':pools,**({'season_context':context} if context else {}),
        **({'top_requirement_context':explicit} if explicit else {}),
        **({'outfit_context':completion.context(items,params,result,selection=selection)} if completion.enabled(params) else {})}

def swap_outfit(items,pools,params,parsed=None,modes=None,similarities=None,harmony_lambda=0):
    modes=modes or DEFAULT_MODES;parsed=parsed or ParsedQuery(raw='').model_dump();matrix=similarities or {}
    ids=params['item_ids']
    # A requested replacement condition must not invalidate the old top before
    # it can be replaced. Still validate every original item with all other rules.
    current_params={**params,'top_requirement':None}
    if len(ids)!=len(set(ids)) or any(k not in items or not eligible(items[k],current_params,modes,float('inf')) for k in ids):raise OutfitError('invalid_current_set')
    if len({slot(items[k]) for k in ids})!=len(ids):raise OutfitError('duplicate_slot')
    replaced=[k for k in ids if slot(items[k])==params['swap_slot']]
    if len(replaced)!=1:raise OutfitError('swap_slot_missing')
    kept=[k for k in ids if k not in replaced];kept_total=sum(items[k]['price'] for k in kept)
    if any(not top_requirement.matches(items[k],params) for k in kept):
        return {'swap_slot':params['swap_slot'],'alternatives':[],'empty_reason':'top_requirement_not_applied',
            'top_requirement_context':top_requirement.context(items,pools,params,modes,eligible)}
    excluded=set(params.get('exclude_item_ids',[]))|set(ids);allowed=[];budget_blocked=False
    score_by={r['item_id']:r['item_score'] for pool in pools.values() for r in pool}
    current_rows=[{'item_id':k,'item_score':score_by.get(k,item_score(items[k],RAW_FALLBACK,RAW_FALLBACK,'supplement',parsed,params,modes))} for k in ids]
    current_parts=set_components(current_rows,items,params['budget'],parsed,modes,matrix,harmony_lambda)
    for row in pools.get(params['swap_slot'],[]):
        key=row['item_id']
        if key not in items or key in excluded:continue
        item=items[key]
        if not eligible(item,params,modes,float('inf')):continue
        if completion.enabled(params):row={**row,'outfit_role':completion.role(item)}
        if item['price']>params['budget']-kept_total:budget_blocked=True;continue
        if modes['SEASON']=='filter' and any(not season_overlap(item,items[k]) for k in kept):continue
        rows=[{'item_id':k,'item_score':score_by.get(k,item_score(items[k],RAW_FALLBACK,RAW_FALLBACK,'supplement',parsed,params,modes))} for k in kept]+[row]
        parts=set_components(rows,items,params['budget'],parsed,modes,matrix,harmony_lambda)
        allowed.append({**public_item(item,row,parts,season=params.get('season')),'delta_price':item['price']-items[replaced[0]]['price'],'delta_set_score':parts['set_score']-current_parts['set_score']})
    allowed.sort(key=lambda r:(-priority(items[r['item_id']],params,modes),-r['set_score'],r['item_id']))
    selector=prefer_swap if params.get('_outfit_policy')=='complete-style-v2' else order_swap
    allowed,style_selection=selector(allowed,items,params,priority,modes)
    context=guidance(items,pools,{**params,'_top_cap':params['budget']-kept_total,'_season_exclude':list(excluded)},modes,eligible) if params['swap_slot']=='top' else None
    explicit=top_requirement.context(items,pools,{**params,'_top_cap':params['budget']-kept_total,'_season_exclude':list(excluded)},modes,eligible) if params['swap_slot']=='top' else None
    return {'current_set_components':current_parts,'score_delta_basis':'same current swap pool and similarity matrix; not a new scoring formula','swap_slot':params['swap_slot'],'alternatives':allowed[:params.get('limit',6)],'empty_reason':None if allowed else explicit['status'] if explicit else 'budget' if budget_blocked else 'no_candidates',**({'season_context':context} if context else {}),**({'style_selection':style_selection} if style_selection else {}),**({'top_requirement_context':explicit} if explicit else {})}
