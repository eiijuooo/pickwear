"""Offline design evidence only; never imports or writes runtime policy/storage."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

import pyarrow.parquet as pq
from persona_rule_audit import hit, quantile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/persona-design-20261128'
BASE = ROOT / 'output/persona-audit-20261128'
CATALOG = ROOT / 'tmp/v1-price-stability-20261125/states/rec-models/index/v20261125-0215'
FIELDS = ('price', 'list_price', 'discount_rate', 'category_l2', 'gender', 'fit', 'color',
          'color_sub', 'material', 'season', 'sleeve', 'length', 'thickness')
TOLERANCE = 1e-12


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def write(name, value):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf8')


def main():
    registry = load(ROOT / 'persona/persona_registry.json')
    old = load(BASE / 'rules.json')
    rows = pq.read_table(CATALOG / 'items.parquet').to_pylist()
    items = [r for r in rows if r['curation_status'] in ('approved', 'flagged')]
    scores = {r['item_id']: r for r in pq.read_table(CATALOG / 'item_persona_scores.parquet').to_pylist()}
    assert hashlib.sha256((CATALOG/'items.parquet').read_bytes()).hexdigest() == old['file_hashes']['items.parquet']
    attributes = {}
    for field in FIELDS:
        counts = Counter(str(v) for r in items for v in (r[field] if isinstance(r[field], list) else [r[field]]))
        attributes[field] = {'missing': sum(r[field] is None or r[field] == [] or r[field] == '' for r in items), 'values': dict(counts)}
    flags = Counter(flag for r in items for flag in r['curation_reasons'])
    matches, details = {}, {}
    for p in registry['personas']:
        k = p['key']
        direct = [r for r in items if any(hit(rule, r, old['price_boundaries']) for rule in p['rules'])]
        absent = [r for r in items if not any(hit(rule, r, old['price_boundaries']) for rule in p['rules'])]
        matches[k] = {r['item_id'] for r in direct}
        categories = defaultdict(lambda: {'total': 0, 'matching': 0})
        for r in items:
            categories[r['category_l2']]['total'] += 1
            categories[r['category_l2']]['matching'] += r['item_id'] in matches[k]
        absent.sort(key=lambda r: scores[r['item_id']][k])
        details[k] = {'registry': p, 'direct_count': len(direct), 'no_direct_count': len(absent),
                      'categories': dict(categories), 'score_without_direct_min': scores[absent[0]['item_id']][k],
                      'score_without_direct_max': scores[absent[-1]['item_id']][k],
                      'no_direct_examples': [{'item': r, 'score': scores[r['item_id']][k]} for r in (absent[0], absent[-1])]}
    overlap = []
    keys = list(matches)
    for i, a in enumerate(keys):
        for b in keys[i+1:]:
            intersection = len(matches[a] & matches[b])
            overlap.append({'a': a, 'b': b, 'intersection': intersection,
                            'jaccard': intersection / len(matches[a] | matches[b]),
                            'share_of_a': intersection / len(matches[a]), 'share_of_b': intersection / len(matches[b])})
    draft = load(ROOT / 'docs/proposals/persona-criteria-v2-draft.json')
    populations = defaultdict(list)
    for r in items:
        if r['price'] and r['price'] > 0 and not r.get('is_bundle') and not set(r['curation_reasons']) & set(draft['price_reference_excluded_flags']):
            populations[r['category_l2']].append(r['price'])
    bounds = {k: {'low': quantile(populations[k], draft['price_quantile']['low']) if len(populations[k]) >= draft['price_reference_min_count'] else None,
                  'count': len(populations[k])} for k in sorted({r['category_l2'] for r in items})}
    threshold_diff = {k: {'old_all_rows': old['price_boundaries'][k]['low'], 'proposed_service_rows': v['low']}
                      for k, v in bounds.items() if v['low'] is None or abs(v['low'] - old['price_boundaries'][k]['low']) > TOLERANCE}
    output = {'catalog_version': old['catalog_version'], 'policy_version': registry['policy_version'],
              'rows': len(rows), 'service_rows': len(items), 'attributes': attributes, 'flags': dict(flags),
              'types': details, 'overlap': overlap, 'proposed_price_boundaries': bounds,
              'price_population_boundary_changes': threshold_diff,
              'onboarding': registry['onboarding'], 'human_evaluators': 0, 'provider_calls': 0}
    write('inventory.json', output)
    print(json.dumps({'service_rows': len(items), 'missing': {k: v['missing'] for k, v in attributes.items()},
                      'direct': {k: v['direct_count'] for k, v in details.items()},
                      'price_boundary_changes': threshold_diff,
                      'largest_overlap': sorted(overlap, key=lambda r: -r['jaccard'])[:3]}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    main()
