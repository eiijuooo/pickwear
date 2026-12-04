"""Read-only offline experiments. No service writes, AI, learning, or UI scoring."""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common.catalog import Catalog
from search_engine.config import DEFAULT_MODES
from search_engine.query_parser import parse_details
from search_engine.retrieval import keyword_candidates
from search_engine.filters import rank_candidates
from persona_rule_audit import hit
from persona_design_inventory import OUT, BASE, load, write

POLICY = load(ROOT/'docs/proposals/persona-criteria-v2-draft.json')
TOP = 5
COMPARE_TOP = 10
OLD_BLEND = .304
DEFAULT_MATERIALS = ('wool',)
BOUND_EPSILON = 1e-12
MODE_OLD = {'lower_price': 'value', 'discount': 'value', 'material': 'quality'}
KEYWORDS = ('니트', '티셔츠', '바지', '재킷')
CAPS = {'니트': 100000, '티셔츠': 60000, '바지': 100000, '재킷': 150000,
        '사진 · 기존 바지': 100000, '사진+문장 · 넉넉한 바지': 100000}
ITEM_FIELDS = ('item_id', 'name', 'price', 'list_price', 'discount_rate', 'price_checked_at',
               'category_l1', 'category_l2', 'fit', 'color', 'color_sub', 'material',
               'gender', 'season', 'sleeve', 'thickness', 'length', 'product_url', 'curation_reasons')


def evidence(row, criterion, bounds, materials=DEFAULT_MATERIALS):
    if criterion == 'lower_price':
        threshold = bounds[row['category_l2']]['low']
        if threshold is None or row.get('is_bundle') or set(row.get('curation_reasons', [])) & set(POLICY['price_reference_excluded_flags']):
            return {'match': None, 'score': 0., 'basis': {'price': row['price'], 'category_q30': threshold, 'reason': 'price_comparison_basis_unconfirmed'}}
        matched = row['price'] <= threshold
        return {'match': matched, 'score': float(matched), 'basis': {'price': row['price'], 'category_q30': threshold}}
    if criterion == 'discount':
        valid = bool(row.get('list_price') and row['list_price'] >= row['price'] > 0)
        matched = valid and (row['list_price']-row['price'])*100 >= POLICY['discount_threshold_percent']*row['list_price']
        return {'match': bool(matched) if valid else None, 'score': row['discount_rate'] if matched else 0.,
                'basis': {'discount_rate': row['discount_rate'], 'threshold': POLICY['discount_threshold'], 'list_price_valid': valid}}
    name = row.get('name', '').casefold()
    conflict = any(marker.casefold() in name for selected in materials for marker in POLICY['material_conflict_markers'].get(selected, []))
    known = bool(row.get('material')) and not conflict
    matched = bool(known and set(row['material']) & set(materials))
    return {'match': matched if known else None, 'score': float(matched),
            'basis': {'registered_materials': row.get('material', []), 'selected_materials': list(materials), 'name_material_conflict': conflict}}


def band_order(rows, criterion, bounds, width=None, score_field='score', evidence_fn=None):
    width = POLICY['relevance_band']['width'] if width is None else width
    maximum = max((r.get(score_field, 0) for r in rows), default=0)
    prepared = []
    for i, row in enumerate(rows):
        ev = evidence_fn(row) if evidence_fn else evidence(row, criterion, bounds)
        prepared.append({**row, 'base_rank': i+1, 'relevance_normalized': row.get(score_field, 0)/maximum if maximum else 0,
                         'priority_evidence': ev})
    if not maximum:
        return prepared
    remaining = prepared[:]
    ordered = []
    group = 0
    while remaining:
        anchor = remaining[0]['relevance_normalized']
        take = 0
        while take < len(remaining) and anchor-remaining[take]['relevance_normalized'] <= width + BOUND_EPSILON:
            take += 1
        band, remaining = remaining[:take], remaining[take:]
        band.sort(key=lambda r: (-r['priority_evidence']['score'],
                                r['price'] if criterion == 'lower_price' and r['priority_evidence']['score'] > 0 else 0,
                                r['base_rank']))
        group += 1
        ordered.extend({**r, 'band': group} for r in band)
    return ordered


def compact(row, criterion, bounds, rank, base_rank):
    return {**{k: row.get(k) for k in ITEM_FIELDS}, 'rank': rank, 'base_rank': base_rank,
            'search_score': row.get('score'), 'vector_score': row.get('vector_score'),
            'combined_score': row.get('combined_score'), 'priority_evidence': evidence(row, criterion, bounds)}


def stats(rows, criterion, bounds):
    top = rows[:TOP]
    return {'top5_ids': [r['item_id'] for r in top],
            'matching': sum(evidence(r, criterion, bounds)['match'] is True for r in top),
            'unknown': sum(evidence(r, criterion, bounds)['match'] is None for r in top),
            'first_match_rank': next((i+1 for i, r in enumerate(rows) if evidence(r, criterion, bounds)['match'] is True), None),
            'mean_price': statistics.mean(r['price'] for r in top) if top else None,
            'mean_search_score': statistics.mean(r.get('score', 0) for r in top) if top else None,
            'fit_counts': dict(Counter(r.get('fit') for r in top)), 'color_counts': dict(Counter(r.get('color') for r in top))}


def hard_filter(rows, cap, category=None, fit=None, colors=None, category_l1=None):
    return [r for r in rows if r['gender'] in ('men', 'unisex') and r['price'] <= cap
            and (not category or r['category_l2'] == category and not set(r['curation_reasons']) & {'category_mismatch', 'l2_unmapped'})
            and (not category_l1 or r['category_l1'] == category_l1 and 'category_mismatch' not in r['curation_reasons'])
            and (not fit or r['fit'] == fit)
            and (not colors or r['color'] in colors and 'color_mismatch' not in r['curation_reasons'])]


def main():
    inv = load(OUT/'inventory.json'); bounds = inv['proposed_price_boundaries']
    http = load(BASE/'http-after.json'); extra = load(BASE/'http-extras.json'); rules = load(BASE/'rules.json')
    catalog = Catalog(ROOT/'tmp/v1-price-stability-20261125/states/rec-models')
    assert catalog.version == POLICY['catalog_version']
    plan = {'status': 'offline_proposal_not_service_execution', 'catalog_version': catalog.version,
            'policy_version': POLICY['policy_version'], 'new_ai_calls': 0, 'human_evaluators': 0,
            'known_sample_reuse_not_blind': True, 'inputs': list(CAPS), 'caps': CAPS,
            'materials': DEFAULT_MATERIALS, 'fixed_initial_candidates': True,
            'success_criterion': 'direct evidence and hard constraints; report relevance/fit/price losses, no satisfaction inference'}
    write('plan.json', plan)
    cases = []
    for query in KEYWORDS:
        bodies = {}
        for key, comparison in http['comparisons'].items():
            rid = comparison[query]['request_id']
            bodies[key] = next(e['body'] for e in http['events'] if e['body'].get('request_id') == rid)
        cases.append((query, bodies['value']['similarity_results'], bodies, 'stored isolated HTTP keyword fallback'))
    rid = extra['comparisons']['photo']['request_id']
    photo = next(e['body'] for e in extra['events'] if e['body'].get('request_id') == rid)
    cases.append(('사진 · 기존 바지', photo['similarity_results'], {'value': photo, 'quality': photo}, 'stored isolated successful image vector cache'))
    combined = load(ROOT/'output/demo-personas-a4-20261127/date-combined.json')
    assert combined['body']['catalog_version'] == catalog.version
    cases.append(('사진+문장 · 넉넉한 바지', combined['body']['similarity_results'],
                  {'value': combined['body'], 'quality': combined['body']}, 'stored Railway combined input; original saved settings retained'))
    results, diagnostics, expansion = [], [], []
    for name, original, bodies, scope in cases:
        base = hard_filter(original, CAPS[name])
        ranks = {r['item_id']: i+1 for i, r in enumerate(base)}
        for criterion, old_key in MODE_OLD.items():
            old_body = bodies[old_key]
            old_order = hard_filter(old_body['personalized_results'], CAPS[name])
            proposed = band_order(base, criterion, bounds)
            assert {r['item_id'] for r in base} == {r['item_id'] for r in proposed}
            assert {r['item_id'] for r in base} == {r['item_id'] for r in old_order}
            assert all(r['price'] <= CAPS[name] for r in proposed)
            inversion_gap = max((b['relevance_normalized']-a['relevance_normalized'] for i, a in enumerate(proposed)
                                 for b in proposed[i+1:] if a['base_rank'] > b['base_rank']), default=0)
            assert inversion_gap <= POLICY['relevance_band']['width'] + BOUND_EPSILON
            casescore = {'name': name, 'criterion': criterion, 'scope': scope, 'request_id': old_body['request_id'],
                        'original_applied_types': old_body.get('applied_persona_scores', 'consult original R1 trace'),
                        'hard_constraints': {'target_audience': 'men', 'product_price_cap': CAPS[name]},
                        'candidate_count_before': len(original), 'candidate_count_after_cap': len(base),
                        'initial_matches': sum(evidence(r, criterion, bounds)['match'] is True for r in base),
                        'base': [compact(r, criterion, bounds, i+1, ranks[r['item_id']]) for i, r in enumerate(base)],
                        'old': [compact(r, criterion, bounds, i+1, ranks[r['item_id']]) for i, r in enumerate(old_order)],
                        'proposed': [compact(r, criterion, bounds, i+1, ranks[r['item_id']]) for i, r in enumerate(proposed)],
                        'metrics': {k: stats(v, criterion, bounds) for k, v in [('base', base), ('old', old_order), ('proposed', proposed)]},
                        'maximum_relevance_inversion': inversion_gap,
                        'sensitivity': {str(w): stats(band_order(base, criterion, bounds, w), criterion, bounds) for w in POLICY['relevance_band']['sensitivity']}}
            results.append(casescore)
        if name not in KEYWORDS:
            continue
        for p in http['registry']:
            direct = [sum(hit(rule, r, rules['price_boundaries']) for rule in p['rules'])/len(p['rules']) for r in base]
            maximum = max(r['score'] for r in base)
            independent = [{**r, 'direct': d, 'diagnostic_score': (1-OLD_BLEND)*r['score']/maximum+OLD_BLEND*d}
                           for r, d in zip(base, direct)]
            independent.sort(key=lambda r: (-r['diagnostic_score'], r['item_id']))
            diagnostics.append({'query': name, 'key': p['key'], 'direct_matches': sum(d > 0 for d in direct),
                                'old_top5': [r['item_id'] for r in hard_filter(bodies[p['key']]['personalized_results'], CAPS[name])[:TOP]],
                                'independent_top5': [{k: r[k] for k in ('item_id','direct','diagnostic_score')} for r in independent[:TOP]],
                                'all_zero_preserves_relevance': [r['item_id'] for r in independent] == [r['item_id'] for r in base] if not any(direct) else None})
        parsed, spans = parse_details(name)
        category = parsed['categories_l2'][0] if len(parsed['categories_l2']) == 1 else None
        for old_key in ('basic', 'quality', 'color_point'):
            p = next(p for p in http['registry'] if p['key'] == old_key)
            direct = lambda r: any(hit(rule, r, rules['price_boundaries']) for rule in p['rules'])
            category_l1 = parsed['category_l1'] if not category else None
            full = hard_filter(list(catalog.items.values()), CAPS[name], category, category_l1=category_l1)
            widened = {}
            for limit in (150, 500):
                candidates = keyword_candidates(catalog, parsed, spans, DEFAULT_MODES, limit=limit)
                ranked, meta = rank_candidates(candidates, catalog, parsed, DEFAULT_MODES, limit, 'keyword', 'men')
                expanded = hard_filter([{**catalog.items[r['item_id']], **r} for r in ranked], CAPS[name], category, category_l1=category_l1)
                widened[str(limit)] = {'count': len(expanded), 'direct': sum(direct(r) for r in expanded),
                                      'examples': [r['item_id'] for r in expanded if direct(r)][:TOP], 'relaxed_by_legacy_engine': meta['relaxed']}
            expansion.append({'query': name, 'old_type': old_key, 'category': category, 'category_l1': category_l1, 'cap': CAPS[name],
                              'initial30_after_constraints': len(base), 'initial_direct': sum(direct(r) for r in base),
                              'expanded_retrieval': widened, 'whole_catalog_same_explicit_constraints': len(full),
                              'whole_catalog_direct': sum(direct(r) for r in full),
                              'whole_catalog_examples': [r['item_id'] for r in full if direct(r)][:TOP]})
    outfit_results = []
    for criterion, key in MODE_OLD.items():
        for anchor in ('1149329','5339819'):
            c = http['comparisons'][key]['outfit-'+anchor]
            sets = c['sets']
            set_rows = []
            for i, members in enumerate(sets):
                unlocked = [r for r in members if not r.get('locked')]
                direct = [evidence(r, criterion, bounds) for r in unlocked]
                total = sum(r['price'] for r in members)
                assert total == members[0]['set_total_price'] and total <= 150000
                assert any(r['item_id'] == anchor and r.get('locked') for r in members)
                set_rows.append({'set_index': i, 'items': members, 'score': members[0]['set_score'], 'price': total,
                                 'evidence': {'score': statistics.mean(e['score'] for e in direct) if direct else 0,
                                              'match': any(e['match'] is True for e in direct), 'basis': direct}})
            set_proposed = band_order(set_rows, criterion, bounds, POLICY['outfit']['compatibility_band'], evidence_fn=lambda r:r['evidence'])
            alternatives = c['swaps'][0]['alternatives']
            old_top = next(r for r in sets[0] if r['slot'] == 'top')
            kept_total = sum(r['price'] for r in sets[0] if r['slot'] != 'top')
            assert all(r['price']+kept_total == r['set_total_price'] <= 150000 and r['delta_price'] == r['price']-old_top['price'] for r in alternatives)
            swap_proposed = band_order(alternatives, criterion, bounds, POLICY['outfit']['compatibility_band'], 'set_score')
            long_alts = [r for r in alternatives if r.get('sleeve') == 'long']
            long_proposed = band_order(long_alts, criterion, bounds, POLICY['outfit']['compatibility_band'], 'set_score')
            outfit_results.append({'criterion':criterion,'old_type':key,'anchor':anchor,'source_request':c['request_id'],
                                   'budget':150000,'season':None,'include_outer':'no',
                                   'set_count':len(sets),'set_order_before':[r['set_index'] for r in set_rows],
                                   'set_order_proposed':[r['set_index'] for r in set_proposed],
                                   'sets':set_rows,'alternative_count':len(alternatives),
                                   'swap_before':alternatives,'swap_proposed':swap_proposed,
                                   'explicit_longsleeve_before':long_alts,'explicit_longsleeve_proposed':long_proposed,
                                   'scope':'fixed existing pool reorder only; no new set construction or human outfit evaluation'})
    result = {'plan': plan, 'policy': POLICY, 'comparisons': results, 'zero_evidence_diagnostic': diagnostics,
              'candidate_expansion': expansion, 'outfit_source_cases': outfit_results,
              'assertions': {'same_candidate_sets': True, 'price_caps': True, 'relevance_band_bound': True,
                             'no_runtime_mutation': True}, 'images': 'read existing local image API only'}
    write('experiments.json', result)
    print(json.dumps({'comparisons':len(results),'diagnostics':len(diagnostics),'expansion':expansion,
                      'outfit_cases':len(outfit_results),
                      'combined_input':combined['input'],'assertions':result['assertions']},ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    main()
