"""Append the user's continuation approval; preserve the original plan and jobs."""
from datetime import datetime, timezone
import json
import msvcrt
import sqlite3
import subprocess
from common.style_artifact import digest
from common.style_policy import policy
from .paths import ROOT, OUT, read, save, sha
from .authorize import APPROVED_QUEUE, APPROVED_PLAN
from .checkpoint import Ledger, StopRun
from . import resume_contract as contract

FOLDER = OUT / 'full-labeling'
RESUME = FOLDER / 'resume-v6-20261203'
EXPECTED_PREVIOUS_ATTEMPTS = 50
MAX_CONCURRENCY = 8


def original_queue():
    return [json.loads(s) for s in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()]


def main():
    plan = read(OUT/'labeling-plan.json')
    assert digest(plan) == APPROVED_PLAN and sha(OUT/'label-queue.jsonl') == APPROVED_QUEUE
    assert digest(policy()) == plan['policy_sha256']
    if (RESUME/'manifest.json').exists():
        raise StopRun('resume_manifest_already_exists_do_not_replace')
    with (FOLDER/'runner.lock').open('r+b') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            ledger = Ledger(FOLDER/'execution.sqlite3', plan, digest(plan))
            stats = ledger.stats()
            assert stats['generation_attempts'] == EXPECTED_PREVIOUS_ATTEMPTS
            assert stats['count_requests'] == EXPECTED_PREVIOUS_ATTEMPTS
            assert stats['unknown_or_inflight_reserved_usd'] == 0
            with ledger.db() as db:
                attempted = {r[0] for r in db.execute('SELECT key FROM jobs WHERE attempts>0 OR counts>0')}
            jobs = original_queue()
            source = {r['item_id']: r['source_row'] for r in map(json.loads, (OUT/'decisions.jsonl').read_text(encoding='utf8').splitlines())}
            pending = []
            for job in jobs:
                if job['job_sha256'] in attempted:
                    continue
                hint = contract.target_hint(source[job['item_id']])
                binding = job['binding'] | {'contract_version': contract.VERSION,
                    'prompt_sha256': contract.prompt_hash(hint), 'target_hint_sha256': digest(hint),
                    'schema_sha256': digest(contract.schema())}
                pending.append(job | {'target_hint': hint, 'binding': binding,
                    'original_binding_sha256': job['job_sha256'],
                    'execution_binding_sha256': digest(binding), 'status': 'approved_unattempted_continuation'})
            assert len(pending) == 9596 and len({j['item_id'] for j in jobs}) == 9646
            RESUME.mkdir(parents=True, exist_ok=True)
            before = RESUME/'original-checkpoint'; before.mkdir()
            original_hash = sha(FOLDER/'execution.sqlite3')
            with sqlite3.connect(before/'execution.sqlite3') as target, ledger.db() as source_db:
                source_db.backup(target)
            for name in ('checkpoint.json', 'STOP', 'result-manifest.json'):
                (before/name).write_bytes((FOLDER/name).read_bytes())
            queue_path = RESUME/'queue.jsonl'
            queue_path.write_text(''.join(json.dumps(j, ensure_ascii=False)+'\n' for j in pending), encoding='utf8')
            approval = {'approved': True,
                'reference': '2026-12-03 user: 첫 50개 검수·중단 보고를 확인했어 ... 미시도 상품만 ... 4→6→최대8 ... 정상이라면 나머지 계속',
                'previous_approval_sha256': sha(FOLDER/'approval.json'), 'original_plan_sha256': APPROVED_PLAN,
                'original_queue_sha256': APPROVED_QUEUE, 'continuation_queue_sha256': sha(queue_path),
                'limits': plan['limits'] | {'workers': MAX_CONCURRENCY},
                'ramp': [4, 6, 8], 'additional_allowance': False, 'attempted_items_must_not_repeat': True,
                'operating_publication': False, 'deployment': False, 'embeddings': 0, 'retries': 0}
            save(RESUME/'approval.json', approval)
            paths = [ROOT/'tools/catalog_final'/n for n in ('resume_contract.py', 'resume_prepare.py', 'resume_run.py', 'resume_control.py', 'checkpoint.py', 'execution_control.py', 'label_run.py', 'common/ai_gateway.py')]
            manifest = {'created_at': datetime.now(timezone.utc).isoformat(),
                'source_sha': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'source_file_sha256': {str(p.relative_to(ROOT)): sha(p) for p in paths},
                'approval_sha256': sha(RESUME/'approval.json'), 'original_plan_sha256': APPROVED_PLAN,
                'original_queue_sha256': APPROVED_QUEUE, 'continuation_queue_sha256': sha(queue_path),
                'original_checkpoint_sha256': original_hash, 'checkpoint_backup_sha256': sha(before/'execution.sqlite3'),
                'previous_stats': stats, 'contract': contract.VERSION, 'schema_sha256': digest(contract.schema()),
                'policy_sha256': plan['policy_sha256'], 'policy_version': plan['policy_version'],
                'model': plan['model'], 'model_version': plan['model_version'], 'remaining_items': len(pending),
                'original_attempted_receipts': {p.name: sha(p) for p in (FOLDER/'receipts').glob('*.json')},
                'original_validation_hashes': {p.name: sha(p) for p in (FOLDER/'validation').glob('*.json')},
                'original_ids_and_job_keys_preserved': True, 'new_generation_calls': 0,
                'price_reference': 'https://aistudio.google.com/docs/models/gemini-3.1-flash-lite',
                'quota_reference': 'https://aistudio.google.com/docs/rate-limits',
                'account_quota_verified': False, 'rate_limits_are_project_shared': True}
            save(RESUME/'manifest.json', manifest)
            with ledger.db(True) as db:
                db.execute('INSERT INTO meta(key,value) VALUES(?,?)', ('resume_v6_manifest_sha256', sha(RESUME/'manifest.json')))
            # Preserve the previous stop verbatim; only the newly approved runner can pass its gate.
            (FOLDER/'STOP').unlink()
            print(json.dumps({'remaining': len(pending), 'previous_attempts': stats['generation_attempts'],
                'previous_cost': stats['known_actual_usd'], 'manifest_sha256': sha(RESUME/'manifest.json')}, ensure_ascii=False))
        finally:
            lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == '__main__': main()
