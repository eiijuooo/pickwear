"""Mac runner for the separately approved immutable supplemental queue only."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import threading
import time
from zoneinfo import ZoneInfo
from PIL import Image
from common.style_artifact import digest
from common.style_policy import policy
from tools.catalog_final.checkpoint import Ledger, StopRun
from tools.catalog_final.execution_control import PaidRateLimiter
from tools.catalog_final.resume_control import QualityControl
from tools.catalog_final.common.ai_gateway import generate, metadata
from . import observation_contract as contract
from .audit import ROOT, OUT, sha, read
from .observe_screening import selected_jobs, ScreenedQualityControl

PROPOSAL = OUT/'reobservation-proposal'
RUN = OUT/'supplemental-observation'
PILOT_SIZE = 50
PROGRESS_SECONDS = 30
MIME_TYPES = {'JPEG':'image/jpeg','PNG':'image/png','WEBP':'image/webp'}
SOURCE_PATHS = ('tools/catalog_followup/observe_run.py', 'tools/catalog_final/execution_control.py',
                'common/style_policy.py', 'common/style_artifact.py',
                'tools/catalog_followup/observe_screening.py')


def now(): return datetime.now(ZoneInfo('Asia/Seoul')).isoformat()


def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.new')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    os.replace(temporary,path)


def preflight():
    plan=read(PROPOSAL/'plan.json');approval=read(PROPOSAL/'approval.json')
    if (approval.get('approved') is not True or approval.get('plan_sha256')!=sha(PROPOSAL/'plan.json')
            or approval.get('limits')!=plan['limits'] or sha(PROPOSAL/'queue.jsonl')!=plan['queue_sha256']
            or sha(PROPOSAL/'item-ids.txt')!=plan['item_ids_sha256']):
        raise StopRun('approval_or_queue_mismatch')
    verified=read(PROPOSAL/'provider-preflight.json')
    if not (verified.get('configured_key_project_match') and verified.get('configured_model_match')):
        raise StopRun('key_project_or_model_unverified')
    for name,expected in plan['source_sha256'].items():
        if sha(ROOT/name)!=expected: raise StopRun('approved_contract_source_changed')
    jobs=[json.loads(line) for line in (PROPOSAL/'queue.jsonl').read_text().splitlines()]
    if len(jobs)!=plan['count'] or len({r['item_id'] for r in jobs})!=len(jobs):
        raise StopRun('queue_count_or_duplicate')
    for job in jobs:
        image=ROOT/job['image']['path']
        if (sha(image)!=job['image']['sha256'] or digest(job['binding'])!=job['job_sha256']
                or job['request_prompt']!=contract.prompt(job['target_hint'])):
            raise StopRun('input_binding_changed')
        with Image.open(image) as im:
            if im.format not in MIME_TYPES or im.format!=job['image']['format']:
                raise StopRun('input_format_changed')
            im.verify()
    frozen={'plan_sha256':sha(PROPOSAL/'plan.json'),'queue_sha256':plan['queue_sha256'],
        'policy_sha256':digest(policy()),'approval_sha256':sha(PROPOSAL/'approval.json'),
        'source_sha256':{p:sha(ROOT/p) for p in SOURCE_PATHS},'model':plan['model']}
    return plan,jobs,frozen


@contextmanager
def exclusive():
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/'runner.lock').open('a+b') as f:
        try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise StopRun('another_runner_active') from None
        try: yield
        finally: fcntl.flock(f,fcntl.LOCK_UN)


def finish(job, record, ledger):
    if record is None:
        return {'stage':'provider_failure','issues':['count_or_transport_failure']}
    state=record.get('status')
    if record.get('rate_limited') or state=='rate_limited':
        return {'stage':'rate_limited','issues':[]}
    if state not in ('ok','invalid_json','incomplete_output'):
        return {'stage':'provider_failure','issues':[state or 'unknown_provider_result']}
    if state!='ok':
        result={'publication':'hold','issues':[state],'stage':'parse_failure'}
    else:
        result=contract.validate(record['value'],record['binding'],job['binding'],job['target_hint'])
        result['stage']=('contract_failure' if not result.get('schema_pass') else 'content_hold'
            if result.get('publication')=='hold' else 'classified_'+result['classification']['state'])
    result.update(item_id=job['item_id'],job_sha256=job['job_sha256'],
        raw_receipt_sha256=sha(RUN/'receipts'/(job['job_sha256']+'.json')),
        human_status='unreviewed',operating_published=False)
    save(RUN/'validation'/(job['job_sha256']+'.json'),result)
    ledger.finish_job(job['job_sha256'],result['stage'],result)
    return result


def run(pilot):
    plan,jobs,frozen=preflight()
    with exclusive():
        if (RUN/'STOP').exists():raise StopRun('stop_file_present')
        old=RUN/('execution-manifest.json' if pilot else 'execution-manifest-r2.json')
        screened=jobs[:PILOT_SIZE] if pilot else selected_jobs(plan,jobs)
        if not pilot:
            frozen.update(previous_execution_manifest_sha256=sha(RUN/'execution-manifest.json'),
                          input_gate_sha256=sha(RUN/'input-gate.json'),
                          pilot_review_sha256=sha(RUN/'pilot-review.json'))
        if old.exists() and read(old)!=frozen:raise StopRun('execution_source_changed')
        save(old,frozen)
        if not pilot:
            review=read(RUN/'pilot-review.json')
            if not (review.get('continue') and review.get('queue_sha256')==plan['queue_sha256']
                    and review.get('plan_sha256')==sha(PROPOSAL/'plan.json')):
                raise StopRun('pilot_review_missing_or_stopped')
        meta=RUN/'provider-metadata.json'
        if not meta.exists():metadata(meta)
        if read(meta).get('name')!='models/'+plan['model']:raise StopRun('provider_model_changed')
        ledger=Ledger(RUN/'execution.sqlite3',plan,digest(plan));ledger.initialize(jobs)
        limiter=PaidRateLimiter(plan['limits']['http_requests_per_minute'],
            plan['limits']['input_tokens_per_minute'],RUN/'rate-state.json')
        stop=threading.Event();quality=QualityControl() if pilot else ScreenedQualityControl()
        clock=time.monotonic();started=now()
        # On resume, do not forget prior repeated errors or their rolling window.
        active_keys={j['job_sha256'] for j in screened}
        for p in sorted((RUN/'validation').glob('*.json'),key=lambda p:p.stat().st_mtime):
            # First-pilot errors remain preserved and quarantined in the input gate.
            # A resumed screened run retains its own repeated-error history.
            if pilot or p.stem in active_keys:quality.record(read(p))
        if quality.reason:raise StopRun(quality.reason)
        before=ledger.stats();run_file=RUN/'runs'/(started.replace(':','-')+'.json')
        report={'started_at':started,'phase':'pilot50' if pilot else 'remainder','before':before,
            'execution_manifest_sha256':sha(old),'status':'running','provider_calls_scope':'supplemental only'}
        save(run_file,report)
        def task(job):
            if stop.is_set() or not ledger.claim(job['job_sha256']):return None
            try:
                body=(ROOT/job['image']['path']).read_bytes()
                record=generate(job,body,MIME_TYPES[job['image']['format']],ledger,limiter,stop,observation=contract,
                    folder=RUN,halt_on_individual_failure=False)
                return finish(job,record,ledger)
            except StopRun as error:
                stop.set();return {'stage':'stop','issues':[str(error)]}
            except Exception as error:
                stop.set()
                result={'stage':'execution_error','issues':[type(error).__name__]}
                ledger.finish_job(job['job_sha256'],'execution_error',result)
                return result
        reason=None;last_progress=0;iterator=iter(screened);active=set()
        with ThreadPoolExecutor(max_workers=plan['limits']['workers']) as pool:
            while not stop.is_set() or active:
                if (RUN/'STOP').exists():stop.set();reason=reason or 'stop_file_present'
                while not stop.is_set() and len(active)<plan['limits']['workers']:
                    job=next(iterator,None)
                    if job is None:break
                    active.add(pool.submit(task,job))
                if not active:break
                done,active=wait(active,timeout=1,return_when=FIRST_COMPLETED)
                for future in done:
                    result=future.result()
                    if result:
                        quality.record(result)
                        if result['stage']=='stop':reason=result['issues'][0];stop.set()
                        if quality.reason:reason=quality.reason;stop.set()
                if time.monotonic()-last_progress>=PROGRESS_SECONDS:
                    summary={'at':now(),'elapsed_seconds':time.monotonic()-clock,**ledger.stats()}
                    save(RUN/'progress.json',summary);print(json.dumps(summary),flush=True)
                    last_progress=time.monotonic()
        if limiter.rate_events and stop.is_set():reason=reason or 'provider_limit_stop'
        after=ledger.stats();status='stopped' if stop.is_set() else 'pilot_review_required' if pilot else 'screened_subset_processed'
        report.update(finished_at=now(),elapsed_seconds=time.monotonic()-clock,status=status,
            stop_reason=reason,after=after,quality_completed=quality.completed,rate_events=limiter.rate_events)
        save(run_file,report);save(RUN/'latest-run.json',report)
        if stop.is_set():save(RUN/'STOP',{'reason':reason,'at':now(),'resume_requires_cause_review':True})
        print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    if args.check_only:
        plan,jobs,_=preflight();print(json.dumps({'ready':True,'count':len(jobs),'new_provider_calls':0}))
    else:run(args.pilot)
