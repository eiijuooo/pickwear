"""Preserve first resumed responses; append a stricter admission guard and review."""
from datetime import datetime, timezone
import json
import msvcrt
import subprocess
from common.style_artifact import digest
from .paths import ROOT, OUT, read, save, sha
from .checkpoint import Ledger, StopRun
from .resume_prepare import FOLDER, RESUME
from . import resume_contract as contract

SCREENED_IDS = ['1753536', '1759490', '1804765', '1841221', '1640339', '1642903', '1654169', '1670498', '1683386',
    '1696909', '1716011', '1738717', '1793993', '1802833', '1976079', '1780641', '1841248', '1953196']


def main():
    if (RESUME/'manifest-r2.json').exists(): raise StopRun('revised_manifest_already_exists')
    plan = read(OUT/'labeling-plan.json'); old = read(RESUME/'manifest.json')
    jobs = [json.loads(s) for s in (RESUME/'queue.jsonl').read_text(encoding='utf8').splitlines()][:50]
    with (FOLDER/'runner.lock').open('r+b') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            ledger = Ledger(FOLDER/'execution.sqlite3', plan, digest(plan)); before = ledger.stats()
            assert before['generation_attempts'] == 100 and before['unknown_or_inflight_reserved_usd'] == 0
            save(RESUME/'revalidation-before.json', {'ledger': before,
                'validation_hashes': {j['job_sha256']: sha(FOLDER/'validation'/(j['job_sha256']+'.json')) for j in jobs}})
            results = []; changed = []
            for job in jobs:
                raw = read(FOLDER/'receipts'/(job['job_sha256']+'.json'))
                assert raw['status'] == 'ok'
                result = contract.validate(raw['value'], raw['binding'], job['binding'], job['target_hint'])
                stage = 'content_hold' if result['publication'] == 'hold' else 'classified_'+result['classification']['state']
                previous = read(FOLDER/'validation'/(job['job_sha256']+'.json'))
                result.update(stage=stage, item_id=job['item_id'], human_status='unreviewed', operating_published=False,
                    original_job_sha256=job['job_sha256'], execution_binding_sha256=job['execution_binding_sha256'],
                    prior_validation_sha256=sha(FOLDER/'validation'/(job['job_sha256']+'.json')),
                    original_observation_modified=False, new_provider_calls=0)
                save(RESUME/'revalidation-r2'/(job['job_sha256']+'.json'), result)
                ledger.finish_job(job['job_sha256'], stage, result)
                if stage != previous['stage'] or result.get('issues') != previous.get('issues'):
                    changed.append({'item_id': job['item_id'], 'before': previous['stage'], 'after': stage,
                        'issues': result['issues'], 'holds': result['content_holds']})
                results.append(result)
            assert all(not r['issues'] for r in results)
            revised = old | {'source_sha': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                'source_file_sha256': {name: sha(ROOT/name) for name in old['source_file_sha256']},
                'validation_version': contract.VALIDATION_VERSION, 'supersedes_manifest_sha256': sha(RESUME/'manifest.json'),
                'revision_reason': 'partial frame admission guard; distinguish correctly identified sweat pants from target contamination',
                'new_network_requests': 0, 'original_request_contract_and_queue_unchanged': True}
            revised['source_file_sha256']['tools/catalog_final/resume_review.py'] = sha(ROOT/'tools/catalog_final/resume_review.py')
            save(RESUME/'manifest-r2.json', revised)
            review = {'at': datetime.now(timezone.utc).isoformat(), 'manifest_sha256': sha(RESUME/'manifest-r2.json'),
                'continue': True, 'reviewer_kind': 'agent_representative_visual_screening_not_human',
                'screened_item_ids': SCREENED_IDS, 'screened_count': len(SCREENED_IDS), 'human_reviewers': 0,
                'original_observation_changes': 0, 'provider_calls_for_guard_revision': 0,
                'automatic_revalidation_count': len(results), 'changed_admission': changed,
                'notes': [
                    '1753536/1759490 correctly identify detail view and leave outline unobservable; individual holds remain.',
                    '1804765 correctly identifies sold sweat pants. sweat_structure scope is unresolved, held, not proven copied top.',
                    '1738717/1802833 partial photographs cannot support auto-admission of full-garment labels; extra guard holds all partial frames.',
                    '1670498 isolates fleece outer without copying shorts; 1793993/1953196 isolate shirts.',
                    'No repeated uncontained target/detail contradiction in the reviewed representative subset; no accuracy percentage claimed.',
                    'Original 50 v5 responses and their three holds are unchanged.'],
                'continue_scope': 'unattempted items only; uncertain items held; repeated critical contract errors still stop'}
            save(RESUME/'pilot-review.json', review)
            print(json.dumps({'revalidation': len(results), 'changed': changed, 'generation_calls': ledger.stats()['generation_attempts'],
                'manifest_sha256': sha(RESUME/'manifest-r2.json'), 'continue': True}, ensure_ascii=False))
        finally:
            lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK,1)


if __name__ == '__main__': main()
