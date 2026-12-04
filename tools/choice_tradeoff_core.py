"""Offline ordering proposals only. No application imports or service writes."""
from copy import deepcopy
import math

SIMILARITY_WINDOW = 0.01  # Review value, not a calibrated perceptual threshold.
WINDOW_SWEEP = (0.005, SIMILARITY_WINDOW, 0.02)
TOP_LIMIT = 5
PRICE_CAPS = (None, 100000, 55300, 55299)
LONG_TOP_TYPES = frozenset(('셔츠/블라우스', '니트/스웨터'))
COLOR_TARGETS = frozenset(('khaki', 'green'))
FLOAT_EPSILON = 1e-12


def color_match(item):
    if item.get('category_l1') != 'pants':
        return False
    if not item.get('color') or 'color_mismatch' in item.get('curation_reasons', []):
        return None
    return item['color'] in COLOR_TARGETS


def price_filter(rows, maximum=None):
    if maximum is not None and (isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 0):
        raise ValueError('Explicit non-negative item-price ceiling required')
    return deepcopy([r for r in rows if maximum is None or r['price'] <= maximum])


def color_first(rows):
    return sorted(deepcopy(rows), key=lambda r: color_match(r) is not True)


def nearby_color(rows, window=SIMILARITY_WINDOW):
    """Anchor each group at its highest score; do not chain adjacent gaps."""
    if not math.isfinite(window) or window < 0:
        raise ValueError('Finite non-negative similarity window required')
    rows = deepcopy(rows)
    scores = [r['vector_score'] for r in rows]
    if any(not math.isfinite(s) for s in scores) or any(a < b for a, b in zip(scores, scores[1:])):
        raise ValueError('Only the saved descending photo similarity order is supported')
    result, start = [], 0
    while start < len(rows):
        end = start + 1
        while end < len(rows) and scores[start] - scores[end] <= window + FLOAT_EPSILON:
            end += 1
        result.extend(color_first(rows[start:end]))
        start = end
    return result


def long_top_match(item):
    sleeve, category = item.get('sleeve'), item.get('category_l2')
    if sleeve is None or category is None:
        return None
    return sleeve == 'long' and category in LONG_TOP_TYPES


def replacement_top(alternative):
    tops = [r for r in alternative['items'] if r['slot'] == 'top']
    if len(tops) != 1:
        raise ValueError('Expected one already-calculated replacement top')
    return tops[0]


def long_first(alternatives, requested=False):
    result = deepcopy(alternatives)
    return sorted(result, key=lambda a: long_top_match(replacement_top(a)) is not True) if requested else result


def max_inversion(before, after):
    old = {r['item_id']: i for i, r in enumerate(before)}
    loss = 0.0
    for i, a in enumerate(after):
        for b in after[i + 1:]:
            if old[a['item_id']] > old[b['item_id']]:
                loss = max(loss, b['vector_score'] - a['vector_score'])
    return loss


def photo_metrics(before, rows):
    top = rows[:TOP_LIMIT]
    old_top = {r['item_id'] for r in before[:TOP_LIMIT]}
    new_top = {r['item_id'] for r in top}
    return {'top_ids': [r['item_id'] for r in top], 'top_count': len(top),
        'color_matches': sum(color_match(r) is True for r in top),
        'color_unknown': sum(color_match(r) is None for r in top),
        'regular_fit': sum(r.get('fit') == 'regular' for r in top),
        'first_color_match': next((i + 1 for i, r in enumerate(rows) if color_match(r) is True), None),
        'prices': [r['price'] for r in top],
        'mean_vector_score': sum(r['vector_score'] for r in top) / len(top) if top else None,
        'max_similarity_inversion': max_inversion(before, rows),
        'entered': [r['item_id'] for r in top if r['item_id'] not in old_top],
        'left': [r['item_id'] for r in before[:TOP_LIMIT] if r['item_id'] not in new_top]}
