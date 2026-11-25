"""Published-base nightly guards and derived evidence; no network or publication."""
import json
from pathlib import Path
import shutil
import time
from unittest.mock import patch

import pyarrow.parquet as pq
from price_stability_stack import ROOT, OUT, OLD, NEW, read, save
from data_pipeline.price_contract import digest, make_plan
from tools.price_refresh import exclusive_json
from tools.price_refresh_job import run
from tools.price_catalog_handoff import sync_job_base

IDS = ('2383006', '6880694', '2383020', '5339819')
CANDIDATE_SHARE, PERSONA_SHARE, EPSILON = .6, .4, 1e-7


def nightly():
    target = OUT / ('nightly-actual-base-' + str(time.time_ns())); (target / 'index').mkdir(parents=True)
    old = OUT / 'states/rec-models/index' / OLD
    shutil.copytree(old, target / 'index' / OLD)
    (target / 'index/current').write_text(OLD + '\n')
    (target / 'processed').mkdir()
    for name in ('items.parquet', 'item_persona_scores.parquet'):
        shutil.copy2(old / name, target / 'processed' / name)
    source = OUT / 'published-data'
    receipt = sync_job_base(source, target, NEW, digest(source / 'index' / NEW / 'manifest.json'), OLD)
    base = target / 'index' / NEW
    before = {n: digest(base / n) for n in ('manifest.json', 'items.parquet', 'item_persona_scores.parquet')}
    result = {'sync': receipt, 'tests': {}, 'new_retailer_verifications': 0, 'published': False}
    result['tests']['no_input'] = run(target, target / 'missing-inbox')
    historical = ROOT / 'tmp/v1-price-review-20261125/input'
    prior = read(historical / 'observations.json')
    stale = target / 'stale-inbox'; stale.mkdir()
    exclusive_json(stale / 'input.json', prior)
    result['tests']['stale'] = run(target, stale)
    assert result['tests']['stale']['results'][0]['status'] == 'stale_base_version'

    # Reuse earlier verified prices only to test same-day no-change/idempotence.
    # This is deliberately NOT a new retailer observation.
    history = target / 'historical-inbox'; history.mkdir()
    unchanged = {**prior, 'base_version': NEW, 'observations': [r for r in prior['observations']
                 if r['item_id'] in IDS and r['status'] == 'verified']}
    for row in unchanged['observations']:
        destination = history / row['evidence_file']; destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(historical / row['evidence_file'], destination)
    exclusive_json(history / 'historical-input.json', unchanged)
    with patch('tools.price_refresh_job.build', side_effect=AssertionError('no-change must not build')):
        result['tests']['historical_no_change'] = run(target, history)
        result['tests']['historical_replay'] = run(target, history)
    assert result['tests']['historical_no_change']['results'][0]['status'] == 'no_change'
    assert result['tests']['historical_replay']['results'][0]['status'] == 'already_processed'

    inbox = target / 'price-recheck-input'; inbox.mkdir()
    blocked = {'schema': prior['schema'], 'base_version': NEW, 'test_only': False, 'observations': [
        {'item_id': key, 'status': 'failed', 'reason': '2026-11-25 current UI not verified: Windows Computer Use could not determine browser URL safely; earlier evidence retained'}
        for key in IDS]}
    exclusive_json(inbox / 'observations.json', blocked)
    plan = make_plan(base, inbox / 'observations.json', pq.read_table(base / 'items.parquet').to_pylist())
    plan_file = target / 'reviewed-no-change-plan.json'
    exclusive_json(plan_file, plan)
    result['tests']['unverified_retained'] = run(target, inbox)
    assert plan['changed_count'] == 0 and len(plan['failures']) == len(IDS)
    assert before == {n: digest(base / n) for n in before}
    assert (target / 'index/current').read_text().strip() == NEW
    assert not any(p.name not in (OLD, NEW, 'current') for p in (target / 'index').iterdir())
    result.update(current=NEW, unchanged_files=before, failed_retained=plan['failures'],
                  plan_sha256=digest(plan_file), input_path=str(inbox / 'observations.json'),
                  plan_path=str(plan_file), no_candidate_created=True)
    save('nightly-current-base.json', result)


def derived_quality(filename='quality-derived.json'):
    tables = {}
    for label in ('rules', 'cached'):
        source = OUT / ('quality-' + label) / 'quality.json'; evidence = read(source)
        values = evidence['requests']['value']['body']['personalized_results']
        quality = evidence['requests']['quality']['body']['personalized_results']
        scores = {r['item_id']: r for r in pq.read_table(OUT / 'published-data/index' / NEW / 'item_persona_scores.parquet').to_pylist()}
        calculations = []
        for persona, rows in [('value', values), ('quality', quality)]:
            body = evidence['requests'][persona]['body']
            weight = next(t['applied_weights']['personalization'] for t in body['trace'] if t.get('applied_weights'))
            candidate_scores = {r['item_id']: r['score'] for r in body['similarity_results']}
            cmin, cmax = min(candidate_scores.values()), max(candidate_scores.values())
            pmax = max(r['personal_score'] for r in rows)
            fits = [scores[r['item_id']][persona] for r in rows]
            lo, hi = min(fits), max(fits)
            for row in rows:
                c = row['personal_components']
                expected = (scores[row['item_id']][persona] - lo) / (hi-lo) if hi > lo else 0
                assert abs(expected - c['persona_norm']) < EPSILON
                candidate = (candidate_scores[row['item_id']]-cmin)/(cmax-cmin) if cmax > cmin else 0
                assert abs(candidate-c['candidate_norm']) < EPSILON
                base = (CANDIDATE_SHARE*candidate+PERSONA_SHARE*weight*expected)/(CANDIDATE_SHARE+PERSONA_SHARE*weight)
                assert abs(base-c['weighted_base']) < EPSILON
                assert abs(base+c['preferred_bonus']+c['avoid_penalty']-row['personal_score']) < EPSILON
                combined = row['combined_components']; blend = body['personal_blend']
                assert abs(combined['search']-(1-blend)*row['score']/cmax) < EPSILON
                assert abs(combined['personal']-blend*row['personal_score']/pmax) < EPSILON
                assert abs(sum(combined.values())-row['combined_score']) < EPSILON
                calculations.append({'persona': persona, 'id': row['item_id'], 'raw_fit': scores[row['item_id']][persona],
                    'candidate_minmax': [lo, hi], 'expected_normalized': expected, 'server_components': c,
                    'personal_score': row['personal_score'], 'combined_score': row['combined_score']})
        tables[label] = {'source_sha256': digest(source), 'calculations': calculations,
            'rows': [{**r, 'api_personal_scores': [values[i]['personal_score'], next(b['personal_score'] for b in quality if b['item_id']==r['id'])]}
                     for i, r in enumerate(evidence['taste_comparison'])]}
    save(filename, tables)


if __name__ == '__main__':
    nightly(); derived_quality()
    print(json.dumps({'nightly': 'passed', 'score_normalization': 'passed', 'provider_calls': 0}))
