"""Reconcile the same ledger and emit an unapproved, non-deployable result pack."""
from collections import Counter
from datetime import datetime, timezone, timedelta
import json
import sqlite3
import subprocess
from common.style_artifact import digest
from .paths import ROOT, OUT, read, save, sha
from .resume_prepare import FOLDER, RESUME, original_queue
from .resume_control import active_manifest_path

KST = timezone(timedelta(hours=9))


def main():
    plan = read(OUT/'labeling-plan.json'); manifest = read(active_manifest_path(RESUME))
    jobs = original_queue()
    with sqlite3.connect('file:'+(FOLDER/'execution.sqlite3').as_posix()+'?mode=ro', uri=True) as db:
        ledger = {r[0]: dict(zip(('key','item_id','status','counts','attempts','reservation','actual'), r))
            for r in db.execute('SELECT key,item_id,status,counts,attempts,reservation,actual FROM jobs')}
    old_holds = read(FOLDER/'quality-holds.json'); counts = Counter(); summaries = []; failures = []; candidate_items = {}
    audit_path = RESUME/'stop-analysis-r3.json'
    audits = {r['item_id']:r for r in read(audit_path)['changed_reasons']} if audit_path.exists() else {}
    semantic_path = RESUME/'semantic-quality-holds.json'
    semantic = read(semantic_path)['items'] if semantic_path.exists() else {}
    usages = Counter(); response_models = Counter(); receipt_hashes = {}; request_contracts = Counter()
    for job in jobs:
        key = job['job_sha256']; entry = ledger[key]; item_id = job['item_id']
        raw_path = FOLDER/'receipts'/(key+'.json'); val_path = FOLDER/'validation'/(key+'.json')
        overlay = RESUME/'revalidation-r2'/(key+'.json')
        if overlay.exists(): val_path = overlay
        raw = read(raw_path) if raw_path.exists() else {}; validation = read(val_path) if val_path.exists() else {}
        original_issues = validation.get('issues', []) + validation.get('content_holds', [])
        issues = list(original_issues)
        if item_id in audits:
            issues = audits[item_id]['after_issues'] + audits[item_id]['after_holds']
        if item_id in semantic:
            state = 'content_hold'; issues.append(semantic[item_id]['reason'])
        elif item_id in old_holds:
            state = 'content_hold'; issues.append(old_holds[item_id]['issue']['kind'])
        elif entry['status'] in ('parse_failure', 'contract_failure', 'execution_error', 'provider_parse_hold',
                'usage_unknown', 'transport_unknown_usage', 'reservation_exceeded'):
            state = 'call_parse_contract_failure'
        elif entry['status'] == 'content_hold' or validation.get('publication') == 'hold':
            state = 'content_hold'
        elif entry['status'].startswith('classified_'):
            state = entry['status'][len('classified_'):]
        elif entry['status'] in ('pending','counted') and not entry['attempts']: state = 'unattempted'
        elif entry['status'] in ('claimed', 'claimed_counted', 'count_started', 'generation_started', 'received_unvalidated'):
            state = 'incomplete_or_inflight'
        elif entry['status'] == 'image_or_binding_hold': state = 'image_hold'
        else: state = 'call_parse_contract_failure'
        counts[state] += 1
        if raw:
            receipt_hashes[key] = sha(raw_path)
            if raw.get('http_status') == 200: counts['HTTP_200'] += 1
            if raw.get('status') == 'ok': counts['JSON_success'] += 1
            response_models[raw.get('response_model', 'unreported')] += 1
            request_contracts[raw.get('binding',{}).get('contract_version','unreported')] += 1
            for name in ('promptTokenCount', 'candidatesTokenCount', 'thoughtsTokenCount'):
                usages[name] += (raw.get('usage') or {}).get(name, 0)
            assert raw['item_id'] == item_id
            assert raw['actual_usd'] == entry['actual'] if 'actual_usd' in raw else entry['actual'] is None
            if entry['actual'] is not None: assert entry['actual'] <= entry['reservation']
        if validation.get('schema_pass'): counts['schema_pass'] += 1
        if validation.get('valid'): counts['automatic_validation_valid'] += 1
        row = {'item_id': item_id, 'original_job_sha256': key, 'state': state, 'issues': issues,
            'generation_attempts': entry['attempts'], 'ledger_status': entry['status'],
            'actual_usd': entry['actual'], 'unconfirmed_reserve_usd': entry['reservation'] if entry['actual'] is None else 0,
            'raw_receipt_sha256': receipt_hashes.get(key), 'validation_sha256': sha(val_path) if val_path.exists() else None,
            'original_validation_issues': original_issues,
            'reason_audit_sha256': sha(audit_path) if item_id in audits else None,
            'semantic_hold_sha256':sha(semantic_path) if item_id in semantic else None,
            'human_reviewed': False, 'published': False}
        summaries.append(row)
        if state in ('content_hold', 'call_parse_contract_failure', 'image_hold', 'incomplete_or_inflight'):
            failures.append(row)
        if state in ('style_evidence', 'neutral_basic', 'outside_supported'):
            value = raw['value']; observed = value.get('features', value)
            candidate_items[item_id] = {'item_id': item_id, **validation['classification'],
                'observations': observed, 'target_observation': value.get('target'), 'binding': raw['binding'],
                'raw_receipt_sha256': receipt_hashes[key], 'validation_sha256': sha(val_path),
                'human_status': 'unreviewed', 'publication': 'not_approved'}
    attempted = sum(r['attempts'] for r in ledger.values())
    actual = sum(r['actual'] or 0 for r in ledger.values())
    reserve = sum(r['reservation'] for r in ledger.values() if r['actual'] is None)
    assert len(ledger) == len(jobs) == 9646 and attempted <= 9646
    assert all(r['attempts'] <= 1 and r['counts'] <= 1 for r in ledger.values())
    assert actual+reserve <= 25
    assert all(sha(FOLDER/'receipts'/name) == expected for name, expected in manifest['original_attempted_receipts'].items())
    assert all(sha(FOLDER/'validation'/name) == expected for name, expected in manifest['original_validation_hashes'].items())
    assert all(sha(FOLDER/'receipts'/name) == expected for name, expected in manifest.get('additional_prior_receipts',{}).items())
    assert all(sha(FOLDER/'validation'/name) == expected for name, expected in manifest.get('additional_prior_validations',{}).items())
    assert all(sha(ROOT/h['path']) == h['sha256'] for h in (plan['history'], plan['earlier_separate_experiment']))
    assert sha(OUT/'label-queue.jsonl') == plan['queue_sha256']
    counts_primary = {k: counts[k] for k in ('style_evidence','neutral_basic','outside_supported','content_hold',
        'call_parse_contract_failure','image_hold','unattempted','incomplete_or_inflight')}
    assert sum(counts_primary.values()) == 9646
    runs = [read(p) for p in sorted((FOLDER/'runs').glob('*.json'))]
    runs += [read(p) for p in sorted((RESUME/'runs').glob('*.json'))]
    complete_runs = [r for r in runs if r.get('finished_at')]
    elapsed = sum(r['elapsed_seconds'] for r in complete_runs)
    started = min(datetime.fromisoformat(r['started_at']) for r in runs)
    finished = max(datetime.fromisoformat(r.get('finished_at', r['started_at'])) for r in runs)
    summary = {'at_kst': datetime.now(KST).isoformat(), 'approved_new_targets': 9646,
        'generation_attempts': attempted, 'count_token_requests': sum(r['counts'] for r in ledger.values()),
        'no_generation_attempt_yet': 9646-attempted, 'partition': counts_primary,
        'HTTP_200': counts['HTTP_200'], 'JSON_success': counts['JSON_success'], 'schema_pass': counts['schema_pass'],
        'automatic_validation_valid': counts['automatic_validation_valid'],
        'original_reused_published': 24, 'original_reused_held': 10, 'new_published': 0, 'human_reviewers': 0,
        'usage_tokens': dict(usages), 'known_token_price_cost_usd': actual,
        'unconfirmed_or_inflight_reserve_usd': reserve, 'remaining_cap_usd': 25-actual-reserve,
        'response_models': dict(response_models), 'execution_elapsed_seconds': elapsed,
        'request_contract_counts':dict(request_contracts),
        'execution_source_versions':sorted({r.get('source_sha','unreported') for r in runs}),
        'effective_attempts_per_minute': attempted/elapsed*60 if elapsed else None,
        'started_at_kst': started.astimezone(KST).isoformat(), 'latest_finish_kst': finished.astimezone(KST).isoformat(),
        'elapsed_including_review_seconds': (finished-started).total_seconds(),
        'new_embeddings': 0, 'automatic_retries': 0, 'duplicate_attempts': 0,
        'all_targets_attempted': attempted == 9646, 'whole_classification_success': False,
        'STOP_present': (FOLDER/'STOP').exists(),
        'stop_reason': read(RESUME/'semantic-stop-trigger.json')['reason'] if (RESUME/'semantic-stop-trigger.json').exists() else
            (FOLDER/'STOP').read_text(encoding='utf8').strip() if (FOLDER/'STOP').exists() else None,
        'runner_stop_file_text':(FOLDER/'STOP').read_text(encoding='utf8').strip() if (FOLDER/'STOP').exists() else None,
        'semantic_hold_cohort':len(semantic),'semantic_newly_held':sum(v['prior_ledger_status'].startswith('classified_') for v in semantic.values()),
        'generation_unattempted_with_count_available':sum(r['status']=='counted' and not r['attempts'] for r in ledger.values()),
        'failed_items_may_not_be_retried_under_this_approval': True,
        'original_observations_and_ledgers_preserved': True, 'original_queue_preserved': True,
        'operating_deployment': False, 'catalog_transition': False,
        'source_sha': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
    save(RESUME/'final-summary.json', summary)
    save(RESUME/'held-and-failed.json', failures)
    (RESUME/'item-checkpoints.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in summaries), encoding='utf8')
    save(RESUME/'unpublished-observations.json', {'approved': False, 'publication': 'not_performed',
        'scope': 'isolated_counterfactual_only_not_release_artifact', 'policy': plan['policy_version'],
        'policy_sha256': plan['policy_sha256'], 'catalog_version': 'v20261203-1935',
        'items': candidate_items, 'held': failures, 'existing_published_24_not_modified': True})
    save(RESUME/'reconciliation.json', {'unique_jobs': len(jobs), 'unique_item_ids': len({j['item_id'] for j in jobs}),
        'attempts': attempted, 'duplicate_attempts': 0, 'original_receipts_unchanged': 50,
        'original_validation_unchanged': 50, 'history_ledgers_unchanged': True,
        'cost_guard_pass': True, 'receipt_hashes': receipt_hashes})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__': main()
