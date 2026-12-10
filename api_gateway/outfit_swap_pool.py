"""Bounded swap supplement from the same catalog, after strict qualification."""
from api_gateway.outfit_pool import eligible, POOL_FILL
from api_gateway.outfit_scores import slot, season_overlap, item_score, RAW_FALLBACK
from api_gateway.outfit_season import priority, assessment
from api_gateway.outfit_swap_style import active, VERSION

DEFAULT_RETURN = 6


def supplement(service, pools, params, parsed, snapshot):
    items = service.catalog.items
    target = params['swap_slot']
    original = pools.get(target, [])
    excluded = set(params['item_ids']) | set(params.get('exclude_item_ids', []))
    kept = [items[key] for key in params['item_ids'] if slot(items[key]) != target]
    cap = params['budget'] - sum(row['price'] for row in kept)
    wanted = min(params.get('limit', DEFAULT_RETURN), POOL_FILL)
    bonus = params.get('_style_bonus', {})

    def qualified(key):
        item = items[key]
        return (key not in excluded and slot(item) == target and eligible(item, params, service.modes, cap)
                and (service.modes['SEASON'] != 'filter' or all(season_overlap(item, row) for row in kept)))

    direct = [r['item_id'] for r in original if bonus.get(r['item_id'], 0) > 0 and qualified(r['item_id'])]
    info = {'policy': VERSION, 'original_count': len(original), 'original_usable_direct': len(direct),
            'added_ids': [], 'maximum_added': POOL_FILL, 'remaining_budget': cap,
            'source': 'same_catalog', 'conditions_relaxed': False}
    if not active(params) or len(direct) >= wanted:
        info['reason'] = 'not_selected' if not active(params) else 'enough_direct_in_existing_pool'
        return pools, info
    seen = {r['item_id'] for r in original}
    candidates = [key for key in items if key not in seen and bonus.get(key, 0) > 0 and qualified(key)]
    anchor = items.get(snapshot.get('anchor_item_id'))
    matrix = {}
    if anchor and anchor['item_id'] in service.catalog.positions:
        vectors = service.catalog.matrix @ service.catalog.matrix[service.catalog.positions[anchor['item_id']]]
        matrix[anchor['item_id']] = dict(zip(service.catalog.ids, map(float, vectors)))
    maximum = max((r['raw'] for pool in pools.values() for r in pool), default=RAW_FALLBACK)
    additions = []
    for key in candidates:
        score = item_score(items[key], RAW_FALLBACK, maximum, 'supplement', parsed, params, service.modes, anchor, matrix)
        additions.append({'item_id': key, 'raw': RAW_FALLBACK, 'role': 'supplement', 'item_score': score,
                          'season_suitability': assessment(items[key], params.get('season'))})
    additions.sort(key=lambda r: (-priority(items[r['item_id']], params, service.modes), -r['item_score'], r['item_id']))
    additions = additions[:max(0, wanted-len(direct))]
    info.update(eligible_direct_outside_pool=len(candidates), added_ids=[r['item_id'] for r in additions],
                reason='bounded_direct_supplement' if additions else 'no_additional_eligible_direct')
    return {**pools, target: original + additions}, info
