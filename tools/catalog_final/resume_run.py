"""Continue only untouched items in the same paid ledger, never publish labels."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone, timedelta
import hashlib
import json
import msvcrt
import threading
import time
from common.style_artifact import digest
from common.style_policy import policy
from tools.railway_quality.paths import client as image_client
from .paths import ROOT, OUT, read, save, sha
from .checkpoint import Ledger, RateLimiter, StopRun
from .execution_control import PaidRateLimiter
from .common.ai_gateway import generate, metadata, client as ai_client
from .label_run import input_image
from .resume_prepare import FOLDER, RESUME, original_queue
from .resume_control import QualityControl, REVIEW_SIZE, verify_manifest, active_manifest_path
from . import resume_contract as contract

PROGRESS_SECONDS = 30
MAX_WORKERS = 8
IMAGE_REQUESTS_PER_MINUTE = 60
KST = timezone(timedelta(hours=9))


def finish(job, record, ledger):
    if not record:
        return {'stage': 'provider_failure', 'issues': ['provider_or_count_failed']}
    status = record.get('status')
    if record.get('rate_limited') or status == 'rate_limited':
        return {'stage': 'rate_limited', 'issues': []}
    if status not in ('ok', 'invalid_json', 'incomplete_output'):
        return {'stage': 'provider_failure', 'issues': [status or 'provider_failure']}
    if status != 'ok':
        result = {'valid': False, 'schema_pass': False, 'publication': 'hold', 'issues': [status], 'stage': 'parse_failure'}
    else:
        result = contract.validate(record['value'], record['binding'], job['binding'], job['target_hint'])
        if not result.get('schema_pass'):
            stage = 'contract_failure'
        elif result.get('publication') == 'hold':
            stage = 'content_hold'
        else:
            stage = 'classified_' + result['classification']['state']
        result['stage'] = stage
    result.update(item_id=job['item_id'], original_job_sha256=job['job_sha256'],
        execution_binding_sha256=job['execution_binding_sha256'], human_status='unreviewed',
        operating_published=False, raw_receipt_sha256=sha(FOLDER/'receipts'/(job['job_sha256']+'.json')))
    save(FOLDER/'validation'/(job['job_sha256']+'.json'), result)
    ledger.finish_job(job['job_sha256'], result['stage'], result)
    return result


def queue(manifest):
    return [json.loads(s) for s in (RESUME/manifest.get('continuation_queue_file', 'queue.jsonl')).read_text(encoding='utf8').splitlines()]


def execute(pilot=False):
    plan = read(OUT/'labeling-plan.json')
    manifest = verify_manifest(FOLDER, RESUME, plan, contract, pilot)
    if digest(policy()) != manifest['policy_sha256']:
        raise StopRun('style_policy_changed')
    if sha(OUT/'label-queue.jsonl') != manifest['original_queue_sha256']:
        raise StopRun('original_approved_queue_changed')
    jobs = queue(manifest)
    old = {j['job_sha256']: j for j in original_queue()}
    for job in jobs:
        if (job['job_sha256'] not in old or old[job['job_sha256']]['item_id'] != job['item_id']
                or old[job['job_sha256']]['image'] != job['image']
                or job['binding']['prompt_sha256'] != hashlib.sha256(job.get('request_prompt', contract.prompt(job['target_hint'])).encode()).hexdigest()
                or digest(job['binding']) != job['execution_binding_sha256']):
            raise StopRun('continuation_job_identity_changed')
    with (FOLDER/'runner.lock').open('r+b') as lock:
        try: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError: raise StopRun('another_label_runner_is_active') from None
        try:
            if (FOLDER/'STOP').exists(): raise StopRun('stop_file_present')
            run_locked(plan, jobs, pilot)
        finally:
            lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def run_locked(plan, jobs, pilot):
    ramp_again = read(active_manifest_path(RESUME)).get('ramp_again', False)
    verified = metadata(RESUME/'model-metadata.json')
    if verified['version'] != plan['model_version']: raise StopRun('provider_model_version_changed')
    ledger = Ledger(FOLDER/'execution.sqlite3', plan, digest(plan))
    ledger.initialize(original_queue())
    limiter = PaidRateLimiter(plan['limits']['aggregate_http_rpm'], plan['limits']['input_tpm'], FOLDER/'rate-state.json')
    image_rate = RateLimiter(IMAGE_REQUESTS_PER_MINUTE, 1)
    stop = threading.Event(); quality = QualityControl()
    started = datetime.now(timezone.utc); start_clock = time.monotonic(); before = ledger.stats()
    run_path = RESUME/'runs'/(started.isoformat().replace(':', '-')+'.json')
    run = {'started_at': started.isoformat(), 'started_at_kst': started.astimezone(KST).isoformat(),
        'pilot': pilot, 'manifest_sha256': sha(active_manifest_path(RESUME)), 'contract': contract.VERSION,
        'validation_version': contract.VALIDATION_VERSION,
        'model_version': verified['version'], 'before': before, 'source_sha': manifest_source(),
        'maximum_workers': MAX_WORKERS, 'rate_cap_http_rpm': limiter.rpm, 'rate_cap_input_tpm': limiter.tpm,
        'provider_quota_verified': False, 'status': 'running'}
    save(run_path, run)
    timings = []; local_results = Counter(); reason = None
    with ai_client() as provider, image_client() as images:
        def task(job):
            if stop.is_set() or not ledger.claim(job['job_sha256']): return None
            phase = 'image'; clock = time.monotonic()
            try:
                body, mime = input_image(job, stop, image_rate, images)
                image_seconds = time.monotonic()-clock; phase = 'provider'
                record = generate(job, body, mime, ledger, limiter, stop,
                    observation=contract, provider_client=provider, halt_on_individual_failure=False)
                if record is None and stop.is_set():
                    return {'stage': 'cancelled_unstarted', 'issues': []}
                result = finish(job, record, ledger)
                result['timing'] = {'image_seconds': image_seconds, 'total_seconds': time.monotonic()-clock}
                return result
            except StopRun as error:
                stop.set()
                return {'stage': 'stop', 'issues': [str(error)]}
            except (ValueError, OSError) as error:
                status = 'image_or_binding_hold' if phase == 'image' else 'parse_failure'
                detail = {'stage': status, 'issues': [type(error).__name__], 'reason': str(error) if phase == 'image' else 'raw_response_preserved'}
                ledger.finish_job(job['job_sha256'], status, detail)
                return detail
            except Exception as error:
                detail = {'stage': 'execution_error', 'issues': [type(error).__name__]}
                ledger.finish_job(job['job_sha256'], 'execution_error', detail); stop.set()
                return detail
        iterator = iter(jobs[:REVIEW_SIZE] if pilot else jobs); active = set(); last_progress = 0; current_workers = None
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            while not stop.is_set() or active:
                if (FOLDER/'STOP').exists(): stop.set(); reason = reason or 'stop_file_present'
                workers = quality.workers(len(limiter.rate_events), pilot_completed=not pilot and not ramp_again)
                if workers != current_workers:
                    quality.worker_changes.append({'at': datetime.now(timezone.utc).isoformat(), 'workers': workers,
                        'completed_in_run': quality.completed, 'rate_events': len(limiter.rate_events)})
                    current_workers = workers
                while not stop.is_set() and len(active) < workers:
                    job = next(iterator, None)
                    if job is None: break
                    active.add(pool.submit(task, job))
                if not active: break
                done, active = wait(active, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    result = future.result()
                    if result:
                        local_results[result['stage']] += 1; quality.record(result)
                        if 'timing' in result: timings.append(result['timing'])
                        if result['stage'] == 'stop': reason = result['issues'][0]
                    if quality.reason:
                        stop.set(); reason = reason or quality.reason
                elapsed = time.monotonic()-start_clock
                if done: save(FOLDER/'checkpoint.json', ledger.stats())
                if elapsed-last_progress >= PROGRESS_SECONDS:
                    stats = ledger.stats(); attempts = stats['generation_attempts']-before['generation_attempts']
                    progress = {'at_kst': datetime.now(KST).isoformat(), 'elapsed_seconds': round(elapsed, 2),
                        'workers': workers, 'new_attempts': attempts, 'new_attempts_per_minute': attempts/elapsed*60,
                        'run_results': dict(local_results), 'stop_reason': reason, **stats}
                    save(RESUME/'progress.json', progress); print(json.dumps(progress, ensure_ascii=False), flush=True)
                    last_progress = elapsed
    stats = ledger.stats()
    if stop.is_set():
        reason = reason or ('provider_limit' if limiter.rate_events else 'provider_or_execution_stop')
        (FOLDER/'STOP').write_text(reason+'\n', encoding='utf8')
    result = run | {'finished_at': datetime.now(timezone.utc).isoformat(), 'elapsed_seconds': time.monotonic()-start_clock,
        'status': 'stopped' if stop.is_set() else 'finished_scope', 'stop_reason': reason,
        'after': stats, 'run_results': dict(local_results), 'worker_changes': quality.worker_changes,
        'timings': timings, 'rate_events': limiter.rate_events}
    save(run_path, result); save(FOLDER/'checkpoint.json', stats)
    print(json.dumps({k: v for k, v in result.items() if k not in ('timings',)}, ensure_ascii=False), flush=True)


def manifest_source():
    import subprocess
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--execute', action='store_true'); parser.add_argument('--pilot', action='store_true')
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({'mode': 'dry-run', 'source': manifest_source(), 'provider_calls': 0, 'approval_required_and_recorded_by': 'resume_prepare'}, ensure_ascii=False))
        return
    execute(args.pilot)


if __name__ == '__main__': main()
