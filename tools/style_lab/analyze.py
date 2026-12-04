"""Summarize frozen outputs without further provider calls or human claims."""
from collections import Counter, defaultdict
import statistics
from .paths import OUT, read, save

THRESHOLD = 2
CATALOG_COUNT = 10246


def labels(result):
    return sorted(s['key'] for s in result.get('value', {}).get('styles', []) if s['degree'] >= THRESHOLD)


def accepted(result):
    return result.get('status') == 'ok' and not result.get('semantic_issues')


def totals(case, products):
    if case['kind'] == 'product':
        return None
    if case['kind'] == 'outfit':
        amount = sum(products[x]['price'] for x in case['items'])
        return {'total': amount, 'sum_matches': amount == case['total'],
                'budget_ok': amount <= case['budget'], 'anchor_kept': case['anchor'] in case['items']}
    before = sum(products[x]['price'] for x in case['before'])
    after = sum(products[x]['price'] for x in case['after'])
    return {'before': before, 'after': after, 'delta': after - before,
            'sum_matches': before == case['before_total'] and after == case['after_total'] and after-before == case['delta'],
            'budget_ok': after <= case['budget'],
            'anchor_kept': case['anchor'] in case['before'] and case['anchor'] in case['after']}


def summarize(samples, records):
    cases = {c['case_id']: c for c in samples['cases']}
    by_kind = defaultdict(list)
    issues = []
    repeats = []
    for key, result in records.items():
        case = cases[key]
        kind = 'repeat' if case['split'] == 'repeat' else case['kind']
        by_kind[kind].append(result)
        if result.get('semantic_issues') or result.get('status') != 'ok':
            issues.append({'case_id': key, 'split': case['split'], 'status': result.get('status'),
                           'issues': result.get('semantic_issues', []), 'returned_labels': labels(result)})
        if kind == 'repeat':
            original = records.get(case['repeat_of'], {})
            repeats.append({'case_id': key, 'original': case['repeat_of'],
                'same_input_hash': original.get('input_sha256') == result.get('input_sha256'),
                'both_contract_valid': accepted(original) and accepted(result),
                'same_state': original.get('value', {}).get('state') == result.get('value', {}).get('state'),
                'same_label_set': labels(original) == labels(result),
                'same_degrees': {s['key']: s['degree'] for s in original.get('value', {}).get('styles', [])} ==
                                {s['key']: s['degree'] for s in result.get('value', {}).get('styles', [])},
                'original_labels': labels(original), 'repeat_labels': labels(result)})
    summaries = {}
    for kind, items in by_kind.items():
        valid = [r for r in items if accepted(r)]
        summaries[kind] = {'count': len(items), 'json_schema_ok': sum(r.get('status') == 'ok' for r in items),
            'contract_ok': len(valid), 'contract_or_transport_hold': len(items)-len(valid),
            'states_valid_only': dict(Counter(r['value']['state'] for r in valid)),
            'labels_valid_only': dict(Counter(k for r in valid for k in labels(r))),
            'multiple_styles_valid_only': sum(len(labels(r)) > 1 for r in valid),
            'provider_seconds_median': statistics.median(r['elapsed_ms']/1000 for r in items),
            'provider_seconds_max': max(r['elapsed_ms']/1000 for r in items),
            'actual_usd': sum(r.get('actual_usd', 0) for r in items)}
    products = by_kind['product']
    holdout = [r for r in products if r['split'] == 'holdout']
    cost = sum(r.get('actual_usd', 0) for r in products) / len(products)
    outfit_rows = []
    for case in samples['cases']:
        if case['kind'] not in ('outfit', 'swap'):
            continue
        result = records.get(case['case_id'], {})
        value = result.get('value', {})
        outfit_rows.append({'case_id': case['case_id'], 'kind': case['kind'], 'review_task': case['context'],
            'contract_ok': accepted(result), 'money_and_lock': totals(case, samples['products']),
            'labels': labels(result), 'judgment': value.get('judgment'), 'swap_effect': value.get('swap_effect'),
            'source_request': case['source_request'], 'service_style_selection': False})
    return {'scope': 'AI structured outputs and offline arithmetic; no human accuracy or satisfaction measurement',
        'catalog_version': samples['catalog_version'], 'criteria_version': samples['criteria_version'],
        'by_kind': summaries, 'holdout': {'count': len(holdout), 'contract_ok': sum(accepted(r) for r in holdout),
            'criteria_tuned_from_holdout': False, 'human_accuracy': None},
        'issues': issues, 'repeat_agreement_not_accuracy': repeats, 'outfits_and_swaps': outfit_rows,
        'expansion': {'catalog_items': CATALOG_COUNT, 'per_product_mean_usd': cost,
            'one_pass_estimate_usd': cost * CATALOG_COUNT, 'with_20_percent_retry_estimate_usd': cost * CATALOG_COUNT * 1.2,
            'meaning': 'same input size/model price; excludes human review, taxes, storage, outfit combinations; NOT authorization'},
        'tokens': {k: sum(r.get('usage', {}).get(k, 0) for r in records.values())
                   for k in ('promptTokenCount', 'candidatesTokenCount', 'thoughtsTokenCount')},
        'human_at_experiment_completion': {'reviewers': 0, 'reviewed': 0, 'corrected': 0, 'held': 0,
                  'accuracy': None, 'satisfaction': None}}


def main():
    samples = read(OUT/'samples.json')
    records = {c['case_id']: read(OUT/'results'/(c['case_id']+'.json')) for c in samples['cases']
               if (OUT/'results'/(c['case_id']+'.json')).exists()}
    result = summarize(samples, records)
    save(OUT/'analysis.json', result)
    print({k: v for k, v in result.items() if k in ('by_kind', 'holdout', 'tokens', 'expansion')})


if __name__ == '__main__':
    main()
