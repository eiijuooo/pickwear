"""Correct overbroad stop semantics; retain all holds, requests and budget."""
from datetime import datetime, timezone
import json
import msvcrt
import sqlite3
import subprocess
from common.style_artifact import digest
from .paths import ROOT, OUT, read, save, sha
from .checkpoint import Ledger, StopRun
from .resume_prepare import FOLDER, RESUME
from . import resume_contract as contract

EXPECTED_ATTEMPTS = 1510
EXPECTED_PENDING = 8136
PRIOR_SOURCE = 'e51f2dda9dc51f7fb04de6fbebd9d37bfd893d8a'


def main():
    if (RESUME/'manifest-r3.json').exists(): raise StopRun('r3_already_prepared')
    old = read(RESUME/'manifest-r2.json'); plan = read(OUT/'labeling-plan.json')
    old_jobs = [json.loads(s) for s in (RESUME/'queue.jsonl').read_text(encoding='utf8').splitlines()]
    with (FOLDER/'runner.lock').open('r+b') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            ledger = Ledger(FOLDER/'execution.sqlite3', plan, digest(plan)); stats = ledger.stats()
            assert stats['generation_attempts'] == EXPECTED_ATTEMPTS
            assert (FOLDER/'STOP').exists()
            with ledger.db() as db:
                rows = {r[0]: {'status':r[1], 'counts':r[2], 'attempts':r[3], 'details':json.loads(r[4]) if r[4] else None}
                    for r in db.execute('SELECT key,status,counts,attempts,details FROM jobs')}
            checkpoint = RESUME/'r3-original-checkpoint'; checkpoint.mkdir()
            with sqlite3.connect(checkpoint/'execution.sqlite3') as target, ledger.db() as source:
                source.backup(target)
            for name in ('STOP','checkpoint.json'):
                (checkpoint/name).write_bytes((FOLDER/name).read_bytes())
            # The trusted prior source is preserved for the five already-counted,
            # never-generated items; do not send countTokens twice for a new prompt.
            source = subprocess.check_output(['git','show',PRIOR_SOURCE+':tools/catalog_final/resume_contract.py'],cwd=ROOT,text=True,encoding='utf8')
            (checkpoint/'prior-observation-contract.py').write_text(source,encoding='utf8')
            namespace = {}; exec(compile(source, 'preserved-prior-contract', 'exec'), namespace)
            pending = []; changed = []; checked = 0; prior_hashes = {}; prior_validations = {}
            for job in old_jobs:
                state = rows[job['job_sha256']]; key = job['job_sha256']
                if state['attempts']:
                    raw_path = FOLDER/'receipts'/(key+'.json')
                    raw = read(raw_path); prior_hashes[raw_path.name] = sha(raw_path)
                    val_path = FOLDER/'validation'/(key+'.json')
                    if val_path.exists(): prior_validations[val_path.name] = sha(val_path)
                    if raw.get('status') != 'ok': continue
                    before = state['details']; after = contract.validate(raw['value'],raw['binding'],job['binding'],job['target_hint'])
                    assert (before['publication'] == 'hold') == (after['publication'] == 'hold'), job['item_id']
                    checked += 1
                    if before['issues'] != after['issues'] or before.get('content_holds') != after.get('content_holds'):
                        changed.append({'item_id':job['item_id'],'before_issues':before['issues'], 'after_issues':after['issues'],
                            'after_holds':after.get('content_holds'), 'admission_unchanged':True})
                    continue
                assert state['status'] in ('pending','counted') and state['counts'] <= 1
                if state['counts']:
                    frozen = namespace['prompt'](job['target_hint'])
                    assert namespace['prompt_hash'](job['target_hint']) == job['binding']['prompt_sha256']
                    pending.append(job | {'request_prompt':frozen, 'prior_count_reused':True})
                else:
                    binding = job['binding'] | {'contract_version':contract.VERSION,
                        'prompt_sha256':contract.prompt_hash(job['target_hint']), 'schema_sha256':digest(contract.schema())}
                    pending.append(job | {'binding':binding,'execution_binding_sha256':digest(binding)})
            assert len(pending) == EXPECTED_PENDING
            assert sum(j.get('prior_count_reused',False) for j in pending) == 5
            queue_path = RESUME/'queue-r3.jsonl'
            queue_path.write_text(''.join(json.dumps(j,ensure_ascii=False)+'\n' for j in pending),encoding='utf8')
            audit = {'at':datetime.now(timezone.utc).isoformat(), 'agent_image_checks':['4424923','4459067'], 'human_checks':0,
                'primary_stop':'two visibility categories grouped as positive whole-outline inference',
                'actual_provider_failures':1, 'cancelled_before_generation':5,
                'raw_stop_message_preserved':(FOLDER/'STOP').read_text(encoding='utf8').strip(),
                'raw_observations_unchanged':True, 'admission_changes':0, 'revalidated':checked, 'changed_reasons':changed,
                'detail':'4424923 has visible local drape; 4459067 returned absent, not present, for a hidden cut. '
                    'Both remain held as partial photographs. The cancel path added five false provider failures after stopping.',
                'model_contract_change':'local drape and whole-outline visibility separated; explicit unavailable vs absent reminder',
                'cost_guard_unchanged':True, 'pacing':'counted input +1024 token safety margin, dollar reservation still full conservative schema/output bound',
                'new_provider_calls':0, 'continue_within_existing_approval':True}
            save(RESUME/'stop-analysis-r3.json',audit)
            paths = list(old['source_file_sha256'])+['tools/catalog_final/resume_r3.py']
            manifest = old | {'created_at':datetime.now(timezone.utc).isoformat(),
                'source_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                'source_file_sha256':{name:sha(ROOT/name) for name in paths},
                'supersedes_manifest_sha256':sha(RESUME/'manifest-r2.json'),
                'continuation_queue_file':'queue-r3.jsonl','continuation_queue_sha256':sha(queue_path),
                'contract':contract.VERSION,'validation_version':contract.VALIDATION_VERSION,
                'remaining_items':len(pending),'previous_stats':stats,'ramp_again':True,
                'review_file':'continuation-r3-review.json','stop_analysis_sha256':sha(RESUME/'stop-analysis-r3.json'),
                'r3_checkpoint_sha256':sha(checkpoint/'execution.sqlite3'),
                'additional_prior_receipts':prior_hashes,'additional_prior_validations':prior_validations,
                'frozen_precount_prompts':5, 'reused_pending_token_counts':5,
                'original_request_contract_and_queue_unchanged':False,
                'original_approved_ids_queue_and_budget_unchanged':True,
                'revision_reason':'separate local drape, uncertain absence and true unsupported shape; preserve all holds and first stop reason'}
            save(RESUME/'manifest-r3.json',manifest)
            save(RESUME/'continuation-r3-review.json',{'manifest_sha256':sha(RESUME/'manifest-r3.json'),
                'continue':True,'provider_calls':0,'human_reviewers':0,'automatic_revalidation':checked,
                'admission_changes':0,'test_summary_sha256':sha(RESUME/'tests-r3.json'),
                'scope':'same approved pending items, no attempted item retried; actual repeated unsupported positive inference still stops'})
            with ledger.db(True) as db:
                db.execute('INSERT INTO meta VALUES(?,?)',('resume_r3_manifest_sha256',sha(RESUME/'manifest-r3.json')))
            assert ledger.stats() == stats
            (FOLDER/'STOP').unlink()
            print(json.dumps({'pending':len(pending),'revalidated':checked,'changed_reasons':changed,
                'attempts':stats['generation_attempts'],'manifest_sha256':sha(RESUME/'manifest-r3.json')},ensure_ascii=False))
        finally:
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


if __name__ == '__main__': main()
