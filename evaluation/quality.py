"""Real recommendation/outfit/search collection. No events or synthetic labels."""
import random
from evaluation.metrics import coverage, diversity, persona_response, outfit_validity, search_metrics, metric
from evaluation.collector import write_json

USERS = 200
TOP_N = 50
BUDGETS = (150000, 200000, 300000, 500000)
SEARCH_TOP_K = 50
REPLAY_SAMPLE = 5


def recommendations(c, catalog, personas, seed):
    rng = random.Random(seed)
    keys = [p['key'] for p in personas]
    categories = sorted({r['category_l2'] for r in catalog.items.values()})
    scenarios = []
    for i in range(USERS):
        weights = {key: rng.random() for key in keys}
        scenarios.append(dict(user_id=f'm6-scenario-{seed}-{i}', top_n=TOP_N,
                              persona_scores=weights, record_impressions=False,
                              target_audience=rng.choice(['all', 'men', 'women']),
                              preferred_fit=rng.choice([None, 'regular', 'slim', 'over']),
                              session_interest={rng.choice(categories): rng.uniform(1, 8)},
                              preferred_terms=[rng.choice(categories)] if i % 2 else []))
    write_json(c.folder/'scenarios.json', {'seed': seed, 'synthetic_inputs_not_labels': True,
                                         'clicks_generated': False, 'inputs': scenarios})
    before = c.bandit_snapshot(); groups = []; raw = []
    for payload in scenarios:
        record = c.call('rec', '/recommend', payload)
        if record['status'] != 200: raise RuntimeError('recommendation_quality_http_failure')
        raw.append(record); groups.append(record['body']['recommendations'])
    persona_groups = {}; persona_records = {}
    for key in keys:
        payload = dict(user_id='m6-controlled-persona', top_n=20, persona_scores={key: 1.0},
                       record_impressions=False)
        record = c.call('rec', '/recommend', payload)
        if record['status'] != 200: raise RuntimeError('persona_http_failure')
        persona_groups[key] = record['body']['recommendations']; persona_records[key] = record
    replay = []
    for i in range(REPLAY_SAMPLE):
        again = c.call('rec', '/recommend', scenarios[i], phase='reproducibility')
        a, b = groups[i], again['body']['recommendations']
        replay.append({'index': i, 'same_ids_and_scores':
                       [(r['item_id'], r['raw_score']) for r in a] == [(r['item_id'], r['raw_score']) for r in b]})
    after = c.bandit_snapshot()
    result = dict(coverage_all=coverage(groups, catalog.counts['all_items']),
                  coverage_service=coverage(groups, catalog.counts['service_items']),
                  diversity_at_10=diversity(groups), persona_response=persona_response(persona_groups),
                  bandit_before=before, bandit_after=after, snapshot_unchanged=before==after,
                  replay=replay, persona_records=persona_records,
                  source='internal /recommend; record_impressions=false; no feature/event writes',
                  scenario_count=USERS, results=[[r['item_id'] for r in g] for g in groups])
    if before != after: raise RuntimeError('controlled_bandit_changed')
    write_json(c.folder/'recommendation.json', result)
    return result


def outfits(c):
    cases = []
    for budget in BUDGETS:
        cases.append(c.call('gateway', '/api/budget-set', dict(user_id='m6-outfit', budget=budget, set_count=3)))
    base = next((r['body']['sets'][0] for r in cases if r['body'].get('sets')), None)
    if base is None: raise RuntimeError('no_outfit_for_fixed_and_swap_evaluation')
    anchor = base[0]
    for budget in BUDGETS:
        cases.append(c.call('gateway', '/api/budget-set', dict(user_id='m6-fixed', budget=budget,
                      set_count=3, anchor_item_id=anchor['item_id'])))
    cases.append(c.call('gateway', '/api/budget-set', dict(user_id='m6-short', budget=max(1,anchor['price']-1),
                                                        anchor_item_id=anchor['item_id'], set_count=3)))
    cases.append(c.call('gateway', '/api/budget-set', dict(user_id='m6-insufficient', budget=1, set_count=3)))
    payload = dict(user_id='m6-outfit', budget=BUDGETS[0], item_ids=[r['item_id'] for r in base], swap_slot='bottom')
    seen = []; swaps = []
    for _ in range(20):
        record = c.call('gateway', '/api/outfit/swap', {**payload, 'exclude_item_ids': list(seen), 'limit':50})
        rows = record['body'].get('alternatives', [])
        record['checks'] = dict(budget=all(r['set_total_price']<=payload['budget'] for r in rows),
                                excluded=not set(seen+payload['item_ids']) & {r['item_id'] for r in rows})
        swaps.append(record); seen.extend(r['item_id'] for r in rows)
        if not rows: break
    result = dict(general=outfit_validity(cases), fixed=outfit_validity(cases, True), cases=cases,
                  swaps=swaps, swap_exhausted=not swaps[-1]['body'].get('alternatives'),
                  swap_payload=payload, scope='returned-set validity plus request yield; no visual quality claim')
    write_json(c.folder/'outfit.json', result)
    return result


def searches(c, dataset):
    cases = []
    for query in dataset:
        record = c.call('gateway', '/api/search', {'query':query['query'], 'top_k':SEARCH_TOP_K})
        if record['status'] != 200 or record['body'].get('search_mode') != 'keyword':
            raise RuntimeError('keyword_search_not_executed')
        cases.append({**query, 'results':record['body']['results'], 'request_id':record['body']['request_id']})
    missing = dict(metric(None, len(dataset), reason='no provenance-verified query vectors in this evaluation; '
                          'fresh isolated cache empty, AI OFF bypasses embeddings'), missing_queries=len(dataset))
    result = dict(dataset_status='draft_not_team_reviewed', reviewed_count=sum(d.get('review_status')=='reviewed' for d in dataset),
                  formal_accuracy=metric(None, len(dataset), reason='requires team-reviewed 30-50 queries'),
                  keyword=search_metrics(cases), vector=missing, hybrid=dict(missing), cases=cases,
                  mrr_scope=f'first AND-condition match in returned top {SEARCH_TOP_K}; none=0',
                  field_mapping={'expect.color_main':'result.color'}, visual_quality_evaluated=False)
    write_json(c.folder/'search.json', result)
    return result
