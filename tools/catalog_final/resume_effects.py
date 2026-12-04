"""Unpaid counterfactual: same candidates and real ASGI calculators, no release."""
import asyncio
import copy
import os
from unittest.mock import patch
from common.style_artifact import digest
from common.style_policy import StyleStore
from tools.catalog_cleanup import environment
from tools.thin_top_policy import harness
from tools.railway_quality.paths import guard
from .paths import ROOT, OUT, DATA, read, save, sha
from .resume_prepare import RESUME

TEST_USER = 'cafe0001-0000-4000-8000-000000000001'
STYLE_BONUS = .02


def summarize():
    result = read(RESUME/'connection-impact.json')
    brief = []
    fields = ('item_id','name','slot','price','set_total_price','delta_price','set_score','locked','sleeve','thickness')
    def concise(rows):
        return [{**{k:r[k] for k in fields if k in r},
            'style':r.get('style_evidence'), 'season':r.get('season_registration')} for r in rows]
    for case in result['cases']:
        old = case['before']; new = case['unpublished_after']
        before = old['board']['sets'][0]; after = new['board']['sets'][0]
        brief.append({'case':case['case'], 'input':case['input'],
            'same_saved_baseline':old['baseline_first_set_matches_saved_rehearsal'],
            'before_top5':concise(old['search'][:5]), 'after_top5':concise(new['search'][:5]),
            'coverage_before':old['search_coverage'], 'coverage_after':new['search_coverage'],
            'before_first_set':concise(before), 'after_first_set':concise(after),
            'first_set_price_difference':sum(r['price'] for r in after)-sum(r['price'] for r in before),
            'first_set_score_difference':after[0]['set_score']-before[0]['set_score'],
            'before_first_swap':concise(old['swap']['alternatives'][:1]),
            'after_first_swap':concise(new['swap']['alternatives'][:1]),
            'fixed_budget_totals':old['fixed_budget_totals'] and new['fixed_budget_totals'],
            'swap_prices_and_explicit_top':old['swap_prices_and_explicit_top'] and new['swap_prices_and_explicit_top'],
            'search_changes':case['search_changes'], 'quality_improvement_confirmed':False})
    save(RESUME/'connection-impact-summary.json', {'scope':result['scope'],'provider_calls':0,
        'human_reviewers':0,'production_changes':0,'cases':brief,
        'environment_issue':'First sandbox launch stalled in asyncio Windows socketpair before any app request; bounded diagnostic preserved; non-sandbox ASGI run completed.'})
    print([{'case':c['case'], 'before_ids':[r['item_id'] for r in c['before_first_set']],
        'after_ids':[r['item_id'] for r in c['after_first_set']],
        'price_difference':c['first_set_price_difference'],'set_score_difference':c['first_set_score_difference']} for c in brief])


async def scenario(case, key, provisional, use_new):
    original = StyleStore.__init__
    def initialize(store, catalog):
        original(store, catalog)
        if use_new:
            assert not set(store.labels) & set(provisional['items'])
            store.labels = {**store.labels, **copy.deepcopy(provisional['items'])}
            store.scope = 'unpublished_counterfactual_not_release'
            store.label_version = 'full-labeling-v6-unpublished@'+digest(provisional)[:12]
            store.artifact = {**store.artifact, 'publication_approved': False, 'artifact_sha256': digest(provisional),
                'held_item_ids': sorted(set(store.artifact.get('held_item_ids', [])) | set(provisional['held']))}
    patcher = patch.object(StyleStore, '__init__', initialize)
    patcher.start()
    try:
        with patch.object(harness, 'SNAPSHOT', DATA):
            svc, client, internal = await harness.create()
    except BaseException:
        patcher.stop()
        raise
    try:
        setting = await harness.select(svc, client, TEST_USER, case['target'], [case['style']])
        ctx = {'user_id': TEST_USER, **guard(setting['applied_style'])}
        flow = read(OUT/'candidate'/key/'flow.json')
        search = next(r['body'] for r in flow['requests'] if r['name'] == 'photo-text')
        ranked = svc.styles.reorder(search['similarity_results'], [case['style']])
        request = next(r for r in flow['requests'] if r['path'] == '/api/budget-set')
        payload = {**request['input'], **ctx}
        response = await client.post('/api/budget-set', json=payload)
        assert response.status_code == 200, response.text
        board = response.json()
        for rows in board['sets']:
            assert any(r['item_id'] == payload['anchor_item_id'] and r['locked'] for r in rows)
            assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= payload['budget']
            assert len({r['item_id'] for r in rows}) == len(rows)
        rows = board['sets'][0]
        swap_request = next(r for r in flow['requests'] if r['path'] == '/api/outfit/swap')
        swap = {**swap_request['input'], **ctx, 'outfit_request_id': board['request_id'],
            'item_ids': [r['item_id'] for r in rows]}
        response = await client.post('/api/outfit/swap', json=swap)
        assert response.status_code == 200, response.text
        alternatives = response.json()
        old_top = next(r for r in rows if r['slot'] == 'top')
        for row in alternatives['alternatives']:
            assert row['set_total_price'] == sum(r['price'] for r in rows)-old_top['price']+row['price'] <= payload['budget']
            assert row['delta_price'] == row['price']-old_top['price']
            if swap.get('top_requirement') == 'thin_long_sleeve':
                assert row['sleeve'] == 'long' and row['thickness'] == 'thin'
        if use_new:
            assert all(svc.styles.evidence(k, [case['style']])['support'] == 0 for k in provisional['held'])
        return {'search': ranked, 'search_coverage': svc.styles.coverage(ranked, [case['style']]),
            'board': board, 'swap': alternatives, 'fixed_budget_totals': True,
            'swap_prices_and_explicit_top': True, 'published': False,
            'baseline_first_set_matches_saved_rehearsal': [[r['item_id'] for r in s] for s in board['sets']] ==
                [[r['item_id'] for r in s] for s in request['body']['sets']]}
    finally:
        await client.aclose()
        await internal.client.aclose()
        patcher.stop()


async def run():
    path = RESUME/'unpublished-observations.json'
    provisional = read(path)
    assert provisional['approved'] is False
    provisional['held'] = {r['item_id']: r for r in provisional['held']}
    cases = read(OUT/'cases.json')
    results = []
    ids = lambda rows: [r['item_id'] for r in rows]
    for key, case in cases.items():
        old = await scenario(case, key, provisional, False)
        new = await scenario(case, key, provisional, True)
        changes = []
        previous = {r['item_id']: r for r in old['search']}
        for row in new['search']:
            before = previous[row['item_id']]
            if row['rank'] != before['rank'] or row['style_bonus'] != before['style_bonus']:
                changes.append({'item_id': row['item_id'], 'name': row.get('name'),
                    'before_rank': before['rank'], 'after_rank': row['rank'],
                    'base_score': row['style_base_score'], 'before_bonus': before['style_bonus'],
                    'after_bonus': row['style_bonus'], 'evidence': row['style_evidence']})
        results.append({'case': key, 'input': case, 'before': old, 'unpublished_after': new,
            'search_changes': changes, 'same_search_order': ids(old['search']) == ids(new['search']),
            'same_first_set': ids(old['board']['sets'][0]) == ids(new['board']['sets'][0]),
            'same_swap_order': ids(old['swap']['alternatives']) == ids(new['swap']['alternatives'])})
    result = {'scope': 'same saved successful-cache search candidates and real StyleStore.reorder; '
        'ASGI gateway/search/rec with Memory Redis and provisional injection, not loader/network/HTTPS verification',
        'catalog_version': provisional['catalog_version'], 'unpublished_observation_sha256': sha(path),
        'source_policy': provisional['policy'], 'base_labels': 24, 'new_candidates': len(provisional['items']),
        'excluded_from_style_scoring': len(provisional['held']), 'style_bonus': STYLE_BONUS,
        'outfit_policy': 'complete-first-v1', 'new_provider_calls': 0, 'human_judgments': 0,
        'production_changes': 0, 'deployment_approved': False, 'cases': results}
    save(RESUME/'connection-impact.json', result)
    print([{'case': r['case'], 'same_search': r['same_search_order'], 'same_first_set': r['same_first_set'],
        'same_swaps': r['same_swap_order'], 'changed_search_scores': len(r['search_changes'])} for r in results])


if __name__ == '__main__':
    import sys
    if '--summarize' in sys.argv:
        summarize()
    else:
        environment.OUT = OUT
        with patch.dict(os.environ, environment.candidate_environment()):
            asyncio.run(run())
        summarize()
