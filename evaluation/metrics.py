"""Pure M6 metrics. Empty denominators are unknown, never perfect scores."""
from itertools import combinations
import numpy as np

COVERAGE_K = 50
DIVERSITY_K = 10
PERSONA_K = 20
HIT_K = 10
COVERAGE_TARGET = .20
DIVERSITY_TARGET = 4
PERSONA_TARGET = .5
OUTFIT_TARGET = .95
FIELD_MAP = {"color_main": "color"}


def metric(value, denominator, target=None, reason=None, lower=True):
    status = "unconfirmed" if value is None else "measured" if target is None else (
        "pass" if (value >= target if lower else value <= target) else "fail")
    return dict(value=value, denominator=denominator, target=target, status=status, reason=reason)


def coverage(rows, total):
    ids = {r['item_id'] for group in rows for r in group[:COVERAGE_K]}
    return {**metric(len(ids)/total if total else None, total, COVERAGE_TARGET,
                    None if total else 'empty_catalog'), 'unique_items': len(ids), 'users': len(rows)}


def diversity(rows):
    values = [len({r['category_l2'] for r in group[:DIVERSITY_K]}) for group in rows]
    return {**metric(sum(values)/len(values) if values else None, len(values), DIVERSITY_TARGET,
                    None if values else 'no_users'), 'per_user': values}


def persona_response(groups):
    pairs = []
    for a, b in combinations(groups, 2):
        left, right = (set(r['item_id'] for r in groups[k][:PERSONA_K]) for k in (a, b))
        union = left | right
        value = 1-len(left & right)/len(union) if union else None
        pairs.append(dict(left=a, right=b, value=value, intersection=len(left & right), union=len(union)))
    values = [p['value'] for p in pairs if p['value'] is not None]
    valid = bool(pairs) and len(values) == len(pairs)
    return {**metric(sum(values)/len(values) if valid else None, len(pairs), PERSONA_TARGET,
                    None if valid else 'missing_persona_results'), 'pairs': pairs}


def outfit_validity(cases, fixed=False):
    selected = [c for c in cases if bool(c['input'].get('anchor_item_id')) == fixed]
    details = []
    for case in selected:
        request = case['input']
        for outfit in case['body'].get('sets', []):
            ids = [r['item_id'] for r in outfit]
            slots = [r['slot'] for r in outfit]
            checks = dict(budget=sum(r['price'] for r in outfit) <= request['budget'],
                          distinct_slots=len(slots) == len(set(slots)), minimum_items=len(outfit) >= 2,
                          anchor=not fixed or request['anchor_item_id'] in ids)
            exclusions = all(not (set(r.get('curation_reasons', [])) & {'bundle', 'category_mismatch'})
                             and not r.get('is_bundle', False) for r in outfit)
            details.append(dict(valid=all(checks.values()), checks=checks, exclusions=exclusions, ids=ids))
    count = len(details)
    return {**metric(sum(d['valid'] for d in details)/count if count else None, count, OUTFIT_TARGET,
                    None if count else 'zero_returned_sets'), 'fixed': fixed, 'requests': len(selected),
            'requested_sets': sum(c['input'].get('set_count', 3) for c in selected), 'returned_sets': count,
            'empty_results': sum(not c['body'].get('sets') for c in selected),
            'budget_shortfall': sum(bool(c['body'].get('budget_shortfall')) for c in selected),
            'http_errors': sum(c['status'] >= 400 for c in selected), 'details': details}


def matches(row, expect):
    if not expect:
        raise ValueError('empty_expectation')
    for key, wanted in expect.items():
        value = row.get(FIELD_MAP.get(key, key))
        if key == 'price_max':
            if row.get('price') is None or row['price'] > wanted: return False
        elif key == 'price_min':
            if row.get('price') is None or row['price'] < wanted: return False
        elif isinstance(value, list):
            if wanted not in value: return False
        elif value != wanted:
            return False
    return True


def search_metrics(cases):
    ranks = [next((i for i, row in enumerate(c['results'], 1) if matches(row, c['expect'])), None)
             for c in cases]
    n = len(ranks)
    return dict(mrr=metric(sum(1/r if r else 0 for r in ranks)/n if n else None, n,
                           reason=None if n else 'no_queries'),
                hit_rate_at_10=metric(sum(r is not None and r <= HIT_K for r in ranks)/n if n else None, n,
                                     reason=None if n else 'no_queries'), first_relevant_ranks=ranks)


def latency(samples, target):
    values = [s['ms'] for s in samples]
    return {**metric(float(np.percentile(values, 95)) if values else None, len(values), target,
                    None if values else 'not_measured', lower=False),
            'p50_ms': float(np.percentile(values, 50)) if values else None,
            'p95_ms': float(np.percentile(values, 95)) if values else None,
            'max_ms': max(values) if values else None, 'samples': samples}


def ai_delta(before, after, requests):
    if before is None or after is None or not requests:
        return metric(None, requests, 0, 'counter_unavailable_or_no_requests')
    delta = sum(after.values())-sum(before.values())
    if delta < 0:
        return metric(None, requests, 0, 'counter_regressed')
    return {**metric(delta/requests, requests, 0, lower=False), 'provider_attempts': delta,
            'before': before, 'after': after, 'usage': None, 'usage_reason': 'no_provider_usage_received'}
