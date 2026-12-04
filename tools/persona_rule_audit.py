"""Independent audit of published scores, without importing the scoring engine."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/persona-audit-20261128'
CATALOG = ROOT / 'tmp/v1-price-stability-20261125/states/rec-models/index/v20261125-0215'
TOLERANCE = 1e-12


def quantile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def hit(rule, row, thresholds):
    value = row.get(rule.get('field'))
    op = rule['op']
    if op == 'in':
        return value in rule['values']
    if op == 'truthy':
        return bool(value)
    if op == 'intersects':
        return any(v in rule['values'] for v in (value or []))
    if op == 'contains_any':
        return any(v.casefold() in (value or '').casefold() for v in rule['values'])
    if op == 'length_at_least':
        return len(value or []) >= rule['value']
    if op == 'at_least':
        return value is not None and value >= rule['value']
    if op == 'price_percentile':
        boundary = thresholds[row['category_l2']][rule['bound']]
        return row['price'] <= boundary if rule['bound'] == 'low' else row['price'] >= boundary
    raise ValueError(op)


def main():
    OUT.mkdir(exist_ok=True)
    registry_path = ROOT / 'persona/persona_registry.json'
    registry = json.loads(registry_path.read_text(encoding='utf8'))
    manifest = json.loads((CATALOG / 'manifest.json').read_text(encoding='utf8'))
    rows = pq.read_table(CATALOG / 'items.parquet').to_pylist()
    stored = {r['item_id']: r for r in pq.read_table(CATALOG / 'item_persona_scores.parquet').to_pylist()}
    groups = defaultdict(list)
    for row in rows:
        groups[row['category_l2']].append(row['price'])
    thresholds = {category: {b: quantile(values, registry['price_percentiles'][b])
                           for b in ('low', 'high')} for category, values in groups.items()}
    diffs, details, counts = [], {}, Counter()
    for row in rows:
        hits = {p['key']: [r['id'] for r in p['rules'] if hit(r, row, thresholds)] for p in registry['personas']}
        raw = {k: len(v) * registry['rule_increment'] + registry['score_smoothing'] for k, v in hits.items()}
        total = sum(raw.values())
        expected = {k: value / total for k, value in raw.items()}
        actual = stored[row['item_id']]
        if any(abs(expected[k] - actual[k]) > TOLERANCE for k in expected):
            diffs.append({'item_id': row['item_id'], 'expected': expected, 'actual': actual})
        assert abs(sum(actual[k] for k in expected) - 1) < TOLERANCE
        assert all(math.isfinite(actual[k]) and actual[k] > 0 for k in expected)
        for k, rules in hits.items():
            for name in rules:
                counts[k + ':' + name] += 1
        details[row['item_id']] = {'item': row, 'hits': hits, 'raw': raw, 'denominator': total,
                                  'scores': expected, 'published_scores': actual,
                                  'category_price_boundaries': thresholds[row['category_l2']]}
    eligible = [d for d in details.values() if d['item']['curation_status'] in ('approved', 'flagged')]
    examples = {}
    for persona in registry['personas']:
        key = persona['key']
        positive = sorted(eligible, key=lambda d: (-len(d['hits'][key]), -d['scores'][key], d['item']['item_id']))
        matching = positive[0]
        negative = [d for d in eligible if not d['hits'][key]]
        # Prefer a nonmatch in the same category for an interpretable comparison.
        negative.sort(key=lambda d: (d['item']['category_l2'] != matching['item']['category_l2'], d['scores'][key], d['item']['item_id']))
        examples[key] = {'registry': persona, 'matching': matching, 'nonmatching': negative[0]}
    edge = {
        'missing_material': sum(not r['material'] for r in rows),
        'discount_exact_boundary': sum(r['discount_rate'] == .3 for r in rows),
        'secondary_color': sum(bool(r['color_sub']) for r in rows),
        'secondary_equals_primary': [r['item_id'] for r in rows if r['color_sub'] and r['color_sub'] == r['color']],
        'multi_material_one_rule': sum(len(set(r['material'] or []) & {'wool', 'cashmere', 'leather', 'linen', 'alpaca'}) > 1 for r in rows),
        'duplicate_material_rows': sum(len(r['material'] or []) != len(set(r['material'] or [])) for r in rows),
        'discount_formula_mismatch': [r['item_id'] for r in rows if r['list_price'] and abs(r['discount_rate'] - max(0, min(1, 1-r['price']/r['list_price']))) > .00001],
    }
    result = {'catalog_version': manifest['catalog_version'], 'policy_version': manifest.get('policy_version'),
        'registry_sha256': hashlib.sha256(registry_path.read_bytes()).hexdigest(),
        'published_registry_sha256': manifest['persona_registry_sha256'],
        'file_hashes': {f: hashlib.sha256((CATALOG/f).read_bytes()).hexdigest() for f in ('items.parquet', 'item_persona_scores.parquet', 'manifest.json')},
        'rows': len(rows), 'service_rows': len(eligible), 'mismatches': diffs,
        'rule_hits': dict(counts), 'price_boundaries': thresholds, 'edge_cases': edge, 'examples': examples,
        'independent_method': 'Linear quantiles, explicit boolean rule matches, one increment per rule, smoothing then six-way normalization; no production scoring import.'}
    assert result['registry_sha256'] == result['published_registry_sha256']
    (OUT / 'rules.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf8')
    print(json.dumps({k:result[k] for k in ('catalog_version','rows','service_rows','edge_cases')},ensure_ascii=False))
    print(json.dumps({'score_mismatches': len(diffs), 'examples': {k:[v['matching']['item']['item_id'],v['nonmatching']['item']['item_id']] for k,v in examples.items()}}))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    main()
