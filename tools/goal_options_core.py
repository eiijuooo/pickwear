"""Isolated proposals, never imported by an application service.

Changes to SPEC 5.5 / 7.4 are review-only. Current scoring functions stay intact.
"""
from collections import Counter
from copy import deepcopy

from api_gateway import outfit as core
from api_gateway.outfit_scores import slot, season_overlap, set_components
from common.schema import ParsedQuery
from search_engine.config import DEFAULT_MODES

COLOR_TARGETS = frozenset(('khaki', 'green'))
FIT_TARGET = 'regular'
NEAT_TOPS = frozenset(('셔츠/블라우스', '니트/스웨터'))
METHOD = 'top_first_optional_outer'


def photo_match(item, goal):
    """Catalog-label judgement, not photo recognition or a human relevance label."""
    if item.get('category_l1') != 'pants':
        return False
    if goal == 'color':
        if 'color_mismatch' in item.get('curation_reasons', []) or not item.get('color'):
            return None
        return item['color'] in COLOR_TARGETS
    if goal == 'fit':
        return None if not item.get('fit') else item['fit'] == FIT_TARGET
    raise ValueError('Choose exactly one known goal')


def priority_order(rows, items, goal):
    """Matching group first, stable production order within each group; no filter."""
    if goal is None:
        return deepcopy(rows)
    return sorted(deepcopy(rows), key=lambda row: photo_match(items[row['item_id']], goal) is not True)


def top_first(items, candidates, params, modes=None, persona_fits=None, similarities=None):
    modes = modes or DEFAULT_MODES
    matrix = similarities or {}
    anchor = items.get(params.get('anchor_item_id'))
    if not anchor or slot(anchor) != 'bottom':
        raise ValueError('This proposal only evaluates a fixed pants item')
    if params.get('include_outer', 'auto') != 'auto':
        return core.build_outfit_sets(items, candidates, params, modes=modes,
            persona_fits=persona_fits, similarities=matrix)
    # The existing no_outer option secures top + fixed pants without reserving an outer.
    base = core.build_outfit_sets(items, candidates, {**params, 'include_outer': 'no'},
        modes=modes, persona_fits=persona_fits, similarities=matrix)
    if not base['sets']:
        return {**base, 'review_method': METHOD}
    pools = base['_pools']
    used = set()
    categories = Counter()
    combined = []
    parsed = ParsedQuery(raw='').model_dump()
    for original in base['sets']:
        assert any(r['slot'] == 'top' for r in original)
        rows = [{'item_id': r['item_id'], 'item_score': r['item_score']} for r in original]
        total = sum(items[r['item_id']]['price'] for r in rows)
        ordered = sorted(pools['outer'], key=lambda r: (
            -(r['item_score'] - core.DIVERSITY_PENALTY * categories[items[r['item_id']]['category_l2']]), r['item_id']))
        for row in ordered:
            key = row['item_id']; item = items[key]
            if key in used or total + item['price'] > params['budget']:
                continue
            if modes['SEASON'] == 'filter' and any(not season_overlap(item, items[r['item_id']]) for r in rows):
                continue
            rows.append(dict(row)); used.add(key); categories[item['category_l2']] += 1
            break
        parts = set_components(rows, items, params['budget'], parsed, modes, matrix)
        combined.append([core.public_item(items[r['item_id']], r, parts,
            r['item_id'] == anchor['item_id']) for r in rows])
    combined.sort(key=lambda rows: (-rows[0]['set_score'], tuple(r['item_id'] for r in rows)))
    return {**base, 'sets': combined, 'set_count': len(combined), 'review_method': METHOD,
        'trace': [*base['trace'], {'stage': 'P1', 'name': '격리 검토: 상의 먼저, 남은 예산의 아우터',
            'source': 'rule', 'status': 'executed', 'in': len(base['sets']), 'out': len(combined),
            'note': 'Preceding O6 is the no_outer intermediate; final components are recalculated with the same production formula.'}]}


def condition(value, allowed):
    return None if value is None else value in allowed


def purpose_checks(rows, purpose):
    """Narrow predeclared screens; never called 'wearable' or user satisfaction."""
    by_slot = {r['slot']: r for r in rows}
    top, bottom, outer = (by_slot.get(s) for s in ('top', 'bottom', 'outer'))
    checks = {'top_exists': bool(top),
        'long_pants': condition((bottom or {}).get('length'), {'long'})}
    if purpose == 'walk':
        checks['non_slim_top'] = condition((top or {}).get('fit'), {'regular', 'over'})
        checks['non_slim_pants'] = condition((bottom or {}).get('fit'), {'regular', 'over'})
        sleeves = [(i or {}).get('sleeve') for i in (top, outer) if i]
        checks['long_sleeved_layer'] = True if 'long' in sleeves else None if None in sleeves else False
    elif purpose == 'neat':
        checks['shirt_or_knit'] = condition((top or {}).get('category_l2'), NEAT_TOPS)
        checks['long_sleeved_top'] = condition((top or {}).get('sleeve'), {'long'})
    else:
        raise ValueError('Unknown declared purpose')
    status = 'fail' if False in checks.values() else 'unknown' if None in checks.values() else 'pass'
    return {'status': status, 'checks': checks,
        'thickness': {r['item_id']: r.get('thickness') for r in rows},
        'note': '카탈로그 조건 관찰입니다. 실제 편안함·보온·착용 의향 평가는 아닙니다.'}
