"""Bounded direct-evidence preference; existing item/set scores remain unchanged."""
from api_gateway.outfit_scores import slot
from api_gateway.outfit_season import set_priority
VERSION='complete-style-v2'
REVISION='complete-style-v2-r2'
MAX_SCORE_LOSS=.01
MAX_COMBINATIONS=20000
MAX_SELECTION_SECONDS=2.0
CLOCK_CHECK_EVERY=128


def active(params):return params.get('_outfit_policy')==VERSION


def conflicts(ids,items,season):
    if not season:return set()
    return {slot(items[k]) for k in ids if items[k].get('season') and season not in items[k]['season']}


def direct(ids,params):
    return [k for k in ids if k!=params.get('anchor_item_id') and params.get('_style_bonus',{}).get(k,0)>0]


def prefer(candidates,base,items,params):
    """Only direct evidence in changing slots; OR, never a per-slot mandate."""
    info={'policy':VERSION,'revision':REVISION,'comparison_scope':'whole_set','score_loss_limit':MAX_SCORE_LOSS,'applied':False,'base_ids':list(base['ids'])}
    evidence=lambda c:c.get('direct_ids',direct(c['ids'],params))
    if not params.get('style_ids') or evidence(base):return base,info
    existing=conflicts(base['ids'],items,params.get('season'))
    allowed=[c for c in candidates if c['season']>=base['season'] and evidence(c)
             and base['parts']['set_score']-c['parts']['set_score']<=MAX_SCORE_LOSS
             and conflicts(c['ids'],items,params.get('season'))<=existing]
    if not allowed:
        info['reason']='no_direct_alternative_within_season_and_loss_bound';return base,info
    chosen=min(allowed,key=lambda c:(-c['season'],-c['parts']['set_score'],c['ids']))
    info.update(applied=True,chosen_ids=list(chosen['ids']),direct_ids=evidence(chosen),
        score_loss=base['parts']['set_score']-chosen['parts']['set_score'],
        price_delta=chosen['parts']['set_total_price']-base['parts']['set_total_price'],
        reason='direct_evidence_within_same_season_and_score_bound')
    return chosen,info


def prefer_swap(rows,items,params,priority,modes):
    if not active(params) or not rows or not params.get('style_ids'):return rows,None
    kept=[k for k in params['item_ids'] if slot(items[k])!=params['swap_slot']]
    candidates=[{'ids':tuple(kept+[r['item_id']]),
        'season':set_priority([{'item_id':k} for k in kept+[r['item_id']]],items,params,modes),
        'direct_ids':direct([r['item_id']],params),
        'parts':{'set_score':r['set_score'],'set_total_price':r['set_total_price']},'row':r} for r in rows]
    chosen,info=prefer(candidates,candidates[0],items,params)
    return [chosen['row']]+[r for r in rows if r['item_id']!=chosen['row']['item_id']],info
