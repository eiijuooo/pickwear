"""Explicit summer/winter top preference, shared by assembly and replacement.

Catalog attributes are evidence for ordering, not a guarantee of warmth. Keep
fallback candidates and fixed items; no provider calls or client-side scores.
"""
POLICY_VERSION = 'top-attributes-v1'
SEASONS = frozenset(('summer', 'winter'))
STRONG = 3
SUITABLE = 2
UNKNOWN = 1
CONFLICT = 0
MISSING_TOP = -1
LIGHT_SLEEVES = frozenset(('short', 'sleeveless', 'three_quarter'))
WARM_TYPES = frozenset(('니트/스웨터', '맨투맨/스웨트셔츠', '후드'))
STATUS = {STRONG: 'preferred', SUITABLE: 'compatible', UNKNOWN: 'uncertain', CONFLICT: 'conflict'}


def active(params, modes):
    return params.get('season') in SEASONS and modes.get('SEASON') != 'off'


def assessment(item, season):
    sleeve, thickness = item.get('sleeve'), item.get('thickness')
    category, tags = item.get('category_l2'), item.get('season', [])
    tier = UNKNOWN
    if season == 'summer':
        if thickness == 'thick':
            tier = CONFLICT
        elif sleeve in LIGHT_SLEEVES and thickness in ('thin', 'normal'):
            tier = STRONG if season in tags else SUITABLE
        elif sleeve == 'long' and thickness == 'thin':
            tier = STRONG if season in tags else SUITABLE
        elif sleeve == 'long' and thickness == 'normal':
            tier = SUITABLE if season in tags else CONFLICT if category in WARM_TYPES else UNKNOWN
    elif season == 'winter':
        if sleeve in LIGHT_SLEEVES:
            tier = CONFLICT
        elif sleeve == 'long' and thickness == 'thick':
            tier = STRONG if season in tags else SUITABLE
        elif sleeve == 'long' and thickness == 'normal':
            tier = STRONG if category in WARM_TYPES and season in tags else SUITABLE if season in tags else UNKNOWN
    return {'season': season, 'priority': tier, 'status': STATUS[tier],
            'evidence': {'season': tags, 'sleeve': sleeve, 'thickness': thickness, 'category_l2': category}}


def priority(item, params, modes):
    if not active(params, modes) or item.get('category_l1') != 'top':
        return CONFLICT
    return assessment(item, params['season'])['priority']


def set_priority(rows, items, params, modes):
    if not active(params, modes):
        return CONFLICT
    top = next((items[r['item_id']] for r in rows if items[r['item_id']]['category_l1'] == 'top'), None)
    return priority(top, params, modes) if top else MISSING_TOP


def top_allowance(pools, items, params, anchor=None):
    if '_top_cap' in params:
        return params['_top_cap']
    reserved = anchor['price'] if anchor else 0
    outer = params.get('include_outer', 'auto')
    with_outer = (anchor and anchor['category_l1'] == 'outer') or outer == 'yes' or (outer == 'auto' and params.get('season') != 'summer')
    for name, category in (('bottom', 'pants'), ('outer', 'outer')):
        if (name == 'outer' and not with_outer) or (anchor and anchor['category_l1'] == category):
            continue
        reserved += min((items[r['item_id']]['price'] for r in pools.get(name, [])), default=0)
    return max(0, params['budget'] - reserved)


def guidance(items, pools, params, modes, eligible, anchor=None, sets=None):
    if not active(params, modes):
        return None
    cap = top_allowance(pools, items, params, anchor)
    excluded = set(params.get('_season_exclude', []))
    suitable = [i for k, i in items.items() if k not in excluded and i.get('category_l1') == 'top'
                and eligible(i, params, modes, float('inf')) and priority(i, params, modes) >= SUITABLE]
    within = sum(i['price'] <= cap for i in suitable)
    minimum = params['budget'] - cap + min(i['price'] for i in suitable) if suitable else None
    return {'policy_version': POLICY_VERSION, 'season': params['season'], 'top_budget_limit': cap,
            'suitable_top_count': within, 'minimum_budget': minimum if minimum and minimum > params['budget'] else None,
            'anchor_conflict': bool(anchor and anchor.get('season') and params['season'] not in anchor['season']),
            'fallback_sets': sum(set_priority(rows, items, params, modes) < SUITABLE for rows in sets or []),
            'missing_top_sets': sum(not any(items[r['item_id']]['category_l1'] == 'top' for r in rows) for rows in sets or [])}
