"""Resume the unchanged paid ledger only after fail-closed closure quarantine."""
from collections import Counter
from datetime import datetime, timezone
import json
import msvcrt
import sqlite3
import subprocess

from common.style_artifact import digest
from common.style_policy import policy
from tools.style_integration.observation import validate as validate_v5
from .paths import ROOT, OUT, read, save, sha
from .checkpoint import Ledger, StopRun
from .resume_prepare import FOLDER, RESUME, original_queue
from . import resume_contract as contract

EXPECTED_ATTEMPTS = 4004
EXPECTED_PENDING = 5642
EXPECTED_PRECOUNTS = 3
PANTS_HOLD = 'pants_concealed_closure_requires_specific_visual_evidence'
BACKUP_NAMES = ('STOP', 'checkpoint.json')
SUMMARY_NAMES = ('final-summary.json', 'result-manifest.json', 'reconciliation.json',
                 'unpublished-observations.json', 'progress.json', 'held-and-failed.json',
                 'semantic-quality-holds.json', 'semantic-stop-trigger.json')


def revalidate(rows, original, prior_jobs):
    """Preserve source bytes and old holds; quarantine whole labels, not features."""
    jobs_by_binding = {}
    for path in (OUT/'label-queue.jsonl', RESUME/'queue.jsonl', RESUME/'queue-r3.jsonl'):
        for line in path.read_text(encoding='utf8').splitlines():
            job = json.loads(line)
            jobs_by_binding[digest(job['binding'])] = job
    prior_holds = read(FOLDER/'quality-holds.json')
    semantic = read(RESUME/'semantic-quality-holds.json')['items']
    counts = Counter(); closures = Counter(); affected = []; changed = []
    receipts = {}; validations = {}
    for key, row in rows.items():
        if not row['attempts']: continue
        raw_path = FOLDER/'receipts'/(key+'.json')
        raw = read(raw_path); receipts[raw_path.name] = sha(raw_path)
        path = FOLDER/'validation'/(key+'.json')
        if path.exists(): validations[path.name] = sha(path)
        assert raw['item_id'] == row['item_id'] == original[key]['item_id']
        if raw.get('status') != 'ok':
            counts['call_failure'] += 1
            continue
        job = jobs_by_binding[digest(raw['binding'])]
        assert job['job_sha256'] == key
        if 'target' in raw['value']:
            result = contract.validate(raw['value'], raw['binding'], job['binding'], job['target_hint'])
        else:
            result = validate_v5(raw['value'], raw['binding'], job['binding'])
            if job['category_l1'] == 'pants' and raw['value'].get('concealed_closure') == 'present':
                result.update(publication='hold', content_holds=[PANTS_HOLD])
        result.update(validation_version=contract.VALIDATION_VERSION, item_id=row['item_id'],
                      raw_receipt_sha256=receipts[raw_path.name], human_status='unreviewed')
        obs = raw['value'].get('features', raw['value'])
        if obs.get('concealed_closure') == 'present':
            closures[job['category_l1']] += 1
            if job['category_l1'] == 'pants':
                assert result['publication'] == 'hold' and PANTS_HOLD in result['content_holds']
                affected.append(row['item_id'])
        # Historical visual holds remain independent, never overwritten by a rerun.
        if row['item_id'] in prior_holds or row['item_id'] in semantic:
            result['publication'] = 'hold'
            result['preserved_prior_hold'] = True
        if row['status'] == 'content_hold':
            assert result['publication'] == 'hold', row['item_id']
        prior_effective_hold = row['status'] == 'content_hold' or row['item_id'] in prior_holds or row['item_id'] in semantic
        if prior_effective_hold != (result['publication'] == 'hold'):
            changed.append({'item_id':row['item_id'], 'new_publication':result['publication']})
        counts['content_hold' if result['publication'] == 'hold' else result['classification']['state']] += 1
        save(RESUME/'revalidation-r4'/(key+'.json'), result)
    assert set(affected) == set(semantic), 'closure_impact_differs_from_preserved_cohort'
    assert not changed, 'revalidation_changed_admission_outside_prior_quarantine'
    audit = {'at':datetime.now(timezone.utc).isoformat(), 'attempted':EXPECTED_ATTEMPTS,
        'partition':dict(counts), 'concealed_closure_by_slot':dict(closures),
        'quarantined_pants':sorted(affected), 'quarantined_count':len(affected),
        'newly_quarantined_beyond_previous_overlay':0, 'all_pants_closure_labels_blocked':True,
        'no_observation_rewritten':True, 'previous_receipts_validations_preserved':True,
        'agent_image_checks':['5735660','2290171'], 'human_checks':0,
        'upper_counterexample':'2290171 has a visible covered front; not the ordinary pants-fly error',
        'scope':'known pants-fly evidence class isolated; other repeated common errors still stop',
        'validation_version':contract.VALIDATION_VERSION, 'provider_calls':0}
    save(RESUME/'closure-impact-r4.json', audit)
    return audit, receipts, validations


def main():
    if (RESUME/'manifest-r4.json').exists(): raise StopRun('r4_already_prepared')
    plan = read(OUT/'labeling-plan.json'); old = read(RESUME/'manifest-r3.json')
    assert sha(OUT/'label-queue.jsonl') == old['original_queue_sha256']
    assert digest(plan) == old['original_plan_sha256'] and digest(policy()) == plan['policy_sha256']
    with (FOLDER/'runner.lock').open('r+b') as lock:
        try: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError: raise StopRun('another_label_runner_is_active') from None
        try:
            ledger = Ledger(FOLDER/'execution.sqlite3', plan, digest(plan)); stats = ledger.stats()
            assert stats['generation_attempts'] == EXPECTED_ATTEMPTS and (FOLDER/'STOP').exists()
            with ledger.db() as db:
                rows = {r[0]:dict(zip(('key','item_id','status','counts','attempts'),r)) for r in
                    db.execute('SELECT key,item_id,status,counts,attempts FROM jobs')}
            assert all(r['attempts'] <= 1 and r['counts'] <= 1 for r in rows.values())
            checkpoint = RESUME/'r4-original-checkpoint'; checkpoint.mkdir()
            with sqlite3.connect(checkpoint/'execution.sqlite3') as target, ledger.db() as source:
                source.backup(target)
            for name in BACKUP_NAMES: (checkpoint/name).write_bytes((FOLDER/name).read_bytes())
            for name in SUMMARY_NAMES: (checkpoint/name).write_bytes((RESUME/name).read_bytes())
            original = {j['job_sha256']:j for j in original_queue()}
            prior_jobs = [json.loads(s) for s in (RESUME/'queue-r3.jsonl').read_text(encoding='utf8').splitlines()]
            audit, receipts, validations = revalidate(rows, original, prior_jobs)
            pending = []
            for job in prior_jobs:
                row = rows[job['job_sha256']]
                if row['attempts']: continue
                assert row['status'] in ('pending','counted')
                request_prompt = job.get('request_prompt', contract.prompt(job['target_hint']))
                import hashlib
                assert hashlib.sha256(request_prompt.encode()).hexdigest() == job['binding']['prompt_sha256']
                pending.append(job | {'request_prompt':request_prompt, 'prior_count_reused':bool(row['counts'])})
            assert len(pending) == EXPECTED_PENDING and sum(j['prior_count_reused'] for j in pending) == EXPECTED_PRECOUNTS
            queue_path = RESUME/'queue-r4.jsonl'
            queue_path.write_text(''.join(json.dumps(j,ensure_ascii=False)+'\n' for j in pending),encoding='utf8')
            approval = read(RESUME/'approval.json') | {'reference':
                'User: isolate closure-evidence error, then finish remaining 5642; validate, publish passed labels, '
                'transition cleaned catalog/artifacts, deploy current Railway, verify and update both demos; '
                'cumulative generation 9646 including 4004, retries0, embeddings0, workers8, pre-tax USD25.',
                'previous_approval_sha256':sha(RESUME/'approval.json'), 'additional_allowance':False,
                'operating_publication':True, 'deployment':True, 'new_screen_design':False,
                'stop_on_unisolated_common_error_or_required_validation_failure':True}
            save(RESUME/'approval-r4.json',approval)
            paths = list(old['source_file_sha256'])+['tools/catalog_final/resume_r4.py']
            manifest = old | {'created_at':datetime.now(timezone.utc).isoformat(),
                'source_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                'source_file_sha256':{name:sha(ROOT/name) for name in paths},
                'supersedes_manifest_sha256':sha(RESUME/'manifest-r3.json'),
                'approval_file':'approval-r4.json','approval_sha256':sha(RESUME/'approval-r4.json'),
                'continuation_queue_file':'queue-r4.jsonl','continuation_queue_sha256':sha(queue_path),
                'review_file':'continuation-r4-review.json','validation_version':contract.VALIDATION_VERSION,
                'remaining_items':len(pending),'previous_stats':stats,'ramp_again':True,
                'r4_checkpoint_sha256':sha(checkpoint/'execution.sqlite3'),
                'additional_prior_receipts':receipts,'additional_prior_validations':validations,
                'frozen_precount_prompts':EXPECTED_PRECOUNTS,'reused_pending_token_counts':EXPECTED_PRECOUNTS,
                'closure_impact_sha256':sha(RESUME/'closure-impact-r4.json'),
                'revision_reason':'activate whole-label quarantine for ordinary pants fly; retain source and all holds'}
            save(RESUME/'manifest-r4.json',manifest)
            save(RESUME/'continuation-r4-review.json',{'manifest_sha256':sha(RESUME/'manifest-r4.json'),
                'continue':True,'provider_calls':0,'human_reviewers':0,'revalidated':EXPECTED_ATTEMPTS,
                'closure_class_isolated':True,'test_summary_sha256':sha(RESUME/'tests-r4.json'),
                'scope':'same ledger, no repeated generation, existing review reused; other common errors stop'})
            with ledger.db(True) as db:
                db.execute('INSERT INTO meta VALUES(?,?)',('resume_r4_manifest_sha256',sha(RESUME/'manifest-r4.json')))
            assert ledger.stats() == stats
            (FOLDER/'STOP').unlink()
            print(json.dumps({'pending':len(pending),'attempts':stats['generation_attempts'],
                'isolation':audit,'manifest_sha256':sha(RESUME/'manifest-r4.json')},ensure_ascii=False))
        finally:
            lock.seek(0); msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


if __name__ == '__main__': main()
