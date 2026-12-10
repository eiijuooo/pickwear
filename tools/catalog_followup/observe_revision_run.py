"""Continue approved IDs with an improved prompt; keep the original ledger."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import json
import threading
import time
from common.style_artifact import digest
from tools.catalog_final.checkpoint import Ledger, StopRun
from tools.catalog_final.execution_control import PaidRateLimiter
from tools.catalog_final.common.ai_gateway import generate, metadata
from .audit import ROOT, OUT, read, sha
from .observe_run import preflight as old_preflight, exclusive, save, now, MIME_TYPES
from .observe_screening import ScreenedQualityControl
from .revision_ledger import RevisionLedger
from .input_revision import DEST
from . import observation_revision as contract

OLD=OUT/'supplemental-observation'
RUN=DEST/'observation-continuation'
INPUT=DEST/'input-review'
REVIEW_SIZE=12
PROGRESS_SECONDS=20
SOURCES=('tools/catalog_followup/observation_revision.py','tools/catalog_followup/revision_ledger.py',
         'tools/catalog_followup/observe_revision_run.py','tools/catalog_followup/observe_screening.py')


def prepare():
    plan,originals,frozen=old_preflight();manifest=read(INPUT/'revision-manifest.json')
    if (sha(INPUT/'revision-queue.jsonl')!=manifest['revision_queue_sha256']
            or sha(INPUT/'decisions.json')!=manifest['decisions_sha256']
            or manifest['original_queue_sha256']!=frozen['queue_sha256']):
        raise StopRun('revision_manifest_changed')
    jobs=[json.loads(x) for x in (INPUT/'revision-queue.jsonl').read_text().splitlines()]
    for j in jobs:
        if j['request_prompt']!=contract.prompt(j['target_hint']) or sha(ROOT/j['image']['path'])!=j['image']['sha256']:
            raise StopRun('revision_prompt_or_image_changed')
    ledger=Ledger(OLD/'execution.sqlite3',plan,digest(plan))
    proxy=RevisionLedger(ledger,originals,jobs)
    frozen.update(revision_manifest_sha256=sha(INPUT/'revision-manifest.json'),
        source_sha256={p:sha(ROOT/p) for p in SOURCES},
        continuation_recovers_input_scope=True,prior_stop_sha256=sha(OLD/'STOP'),
        original_receipts={p.name:sha(p) for p in (OLD/'receipts').glob('*.json')},
        operating_publication=False)
    return plan,jobs,proxy,frozen


def finish(job,raw,ledger):
    if not raw:return {'stage':'provider_failure','issues':['count_or_transport_failure']}
    state=raw.get('status')
    if raw.get('rate_limited') or state=='rate_limited':return {'stage':'rate_limited','issues':[]}
    if state!='ok':result={'publication':'hold','stage':'provider_failure','issues':[state]}
    else:
        result=contract.validate(raw['value'],raw['binding'],job['binding'],job['target_hint'])
        result['stage']=('contract_failure' if not result.get('schema_pass') else
            'content_hold' if result.get('publication')=='hold' else 'classified_'+result['classification']['state'])
    result.update(item_id=job['item_id'],job_sha256=job['job_sha256'],
        original_job_sha256=job['original_job_sha256'],raw_receipt_sha256=sha(RUN/'receipts'/(job['job_sha256']+'.json')),
        human_status='unreviewed',operating_published=False)
    save(RUN/'validation'/(job['job_sha256']+'.json'),result)
    ledger.finish_job(job['job_sha256'],result['stage'],result)
    return result


def run(pilot=False):
    with exclusive():
        plan,jobs,ledger,frozen=prepare()
        if (RUN/'STOP').exists():raise StopRun('continuation_stop_requires_review')
        path=RUN/'execution-manifest.json'
        if path.exists() and read(path)!=frozen:raise StopRun('execution_changed')
        save(path,frozen)
        if not pilot:
            review=read(RUN/'first-review.json')
            if not review.get('continue') or review['execution_manifest_sha256']!=sha(path):raise StopRun('first_review_pending')
        if not (RUN/'provider-metadata.json').exists():metadata(RUN/'provider-metadata.json')
        if read(RUN/'provider-metadata.json')['name']!='models/'+plan['model']:raise StopRun('model_changed')
        selected=jobs[:REVIEW_SIZE] if pilot else jobs
        limiter=PaidRateLimiter(plan['limits']['http_requests_per_minute'],plan['limits']['input_tokens_per_minute'],OLD/'rate-state.json')
        stop=threading.Event();quality=ScreenedQualityControl()
        for p in sorted((RUN/'validation').glob('*.json')):quality.record(read(p))
        if quality.reason:raise StopRun(quality.reason)
        before=ledger.stats();started=now();clock=time.monotonic();active=set();it=iter(selected);last=0;reason=None
        def task(j):
            if stop.is_set() or not ledger.claim(j['job_sha256']):return None
            try:
                raw=generate(j,(ROOT/j['image']['path']).read_bytes(),MIME_TYPES[j['image']['format']],ledger,
                    limiter,stop,observation=contract,folder=RUN,halt_on_individual_failure=False)
                return finish(j,raw,ledger)
            except StopRun as error:stop.set();return {'stage':'stop','issues':[str(error)]}
            except Exception as error:
                stop.set();r={'stage':'execution_error','issues':[type(error).__name__]}
                ledger.finish_job(j['job_sha256'],'execution_error',r);return r
        with ThreadPoolExecutor(max_workers=plan['limits']['workers']) as pool:
            while not stop.is_set() or active:
                if (RUN/'STOP').exists():stop.set();reason='stop_file_present'
                while not stop.is_set() and len(active)<plan['limits']['workers']:
                    j=next(it,None)
                    if j is None:break
                    active.add(pool.submit(task,j))
                if not active:break
                done,active=wait(active,timeout=1,return_when=FIRST_COMPLETED)
                for f in done:
                    r=f.result()
                    if not r:continue
                    quality.record(r)
                    if r['stage']=='stop':reason=r['issues'][0];stop.set()
                    if quality.reason:reason=quality.reason;stop.set()
                if time.monotonic()-last>=PROGRESS_SECONDS:
                    print(json.dumps({'at':now(),**ledger.stats()}),flush=True);last=time.monotonic()
        report={'started_at':started,'finished_at':now(),'elapsed_seconds':time.monotonic()-clock,
            'before':before,'after':ledger.stats(),'pilot':pilot,'stop_reason':reason,
            'rate_events':limiter.rate_events,'status':'stopped' if stop.is_set() else 'processed_selected'}
        save(RUN/'runs'/(started.replace(':','-')+'.json'),report)
        if stop.is_set():save(RUN/'STOP',report)
        print(json.dumps(report),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pilot',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
    if a.check_only:
        plan,jobs,ledger,_=prepare();print(json.dumps({'ready':len(jobs),'ledger':ledger.stats(),'new_calls':0}))
    else:run(a.pilot)
