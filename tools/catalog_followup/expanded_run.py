"""Execute remaining approved products once, with shared cost and cohort containment."""
import argparse
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
import json
import threading
import time
from common.style_artifact import digest
from tools.catalog_final.checkpoint import StopRun
from tools.catalog_final.execution_control import PaidRateLimiter
from tools.catalog_final.common.ai_gateway import generate,metadata
from .audit import ROOT,OUT,read,sha
from .expanded_audit import DEST,LEDGER
from .expanded_ledger import ExpandedLedger
from .expanded_quality import Quality
from .observe_run import exclusive,save,now,MIME_TYPES
from . import observation_local as contract

RUN=DEST/'observation'
PROGRESS=20
FIRST_RAMP=50
SECOND_RAMP=100
INITIAL_WORKERS=4
MIDDLE_WORKERS=6
MAX_WORKERS=8
MAX_P95_MS=20000
SOURCES=('tools/catalog_followup/expanded_run.py','tools/catalog_followup/expanded_ledger.py',
    'tools/catalog_followup/expanded_quality.py','tools/catalog_final/execution_control.py')


def prepare():
    amendment=read(DEST/'scope-amendment.json')
    if (sha(DEST/'expansion-queue.jsonl')!=amendment['queue_sha256'] or digest(contract.schema())!=amendment['schema_sha256']):
        raise StopRun('expanded_queue_or_schema_changed')
    for p,h in amendment['source_sha256'].items():
        if sha(ROOT/p)!=h:raise StopRun('expanded_contract_source_changed:'+p)
    jobs=[json.loads(x) for x in (DEST/'expansion-queue.jsonl').read_text().splitlines()]
    for j in jobs:
        if (sha(ROOT/j['image']['path'])!=j['image']['sha256'] or digest(j['binding'])!=j['job_sha256']
            or j['request_prompt']!=contract.prompt(j['target_hint'])):raise StopRun('expanded_input_changed')
    frozen={'amendment_sha256':sha(DEST/'scope-amendment.json'),
        'source_sha256':{p:sha(ROOT/p) for p in SOURCES},'queue_sha256':amendment['queue_sha256']}
    return amendment,jobs,frozen


def finish(job,raw,ledger):
    if not raw:result={'publication':'hold','stage':'provider_failure','issues':['count_or_transport_failure']}
    elif raw.get('status')!='ok':
        state=raw.get('status');result={'publication':'hold','stage':'parse_failure' if state in ('invalid_json','incomplete_output') else 'provider_failure','issues':[state]}
    else:
        result=contract.validate(raw['value'],raw['binding'],job['binding'],job['target_hint'])
        result['stage']='contract_failure' if not result['schema_pass'] else 'content_hold' if result['publication']=='hold' else 'classified_'+result['classification']['state']
    receipt=RUN/'receipts'/(job['job_sha256']+'.json')
    result.update(item_id=job['item_id'],job_sha256=job['job_sha256'],request_kind=job['request_kind'],
        raw_receipt_sha256=sha(receipt) if receipt.exists() else None,human_status='unreviewed',operating_published=False)
    save(RUN/'validation'/(job['job_sha256']+'.json'),result)
    ledger.finish_job(job['job_sha256'],result['stage'],result)
    return result


def run(limit=None):
    with exclusive():
        amendment,jobs,frozen=prepare()
        if (RUN/'STOP').exists():raise StopRun('global_stop_cause_requires_resolution')
        if (RUN/'execution-manifest.json').exists() and read(RUN/'execution-manifest.json')!=frozen:
            raise StopRun('execution_changed')
        save(RUN/'execution-manifest.json',frozen)
        preflight=read(DEST/'provider-preflight.json')
        if not preflight['configured_key_project_match'] or preflight['limits']['RPD']-preflight['observed_usage']['RPD']<len(jobs):
            raise StopRun('provider_project_or_daily_headroom_unverified')
        if not (RUN/'provider-metadata.json').exists():metadata(RUN/'provider-metadata.json')
        if read(RUN/'provider-metadata.json')['name']!='models/'+amendment['model']:raise StopRun('model_changed')
        ledger=ExpandedLedger(LEDGER,read(OUT/'reobservation-proposal/plan.json'),amendment,jobs)
        quality=Quality();known={j['job_sha256']:j for j in jobs};elapsed=[]
        for path in sorted((RUN/'validation').glob('*.json'),key=lambda p:p.stat().st_mtime):
            quality.record(known[path.stem],read(path))
        if quality.reason:raise StopRun(quality.reason)
        limiter=PaidRateLimiter(amendment['limits']['http_requests_per_minute'],amendment['limits']['input_tokens_per_minute'],OUT/'supplemental-observation/rate-state.json')
        stop=threading.Event();started=now();clock=time.monotonic();last=0;active=set();iterator=iter(jobs)
        before=ledger.stats();completed=0;scheduled=0;reason=None;workers=INITIAL_WORKERS;ramps=[]
        def task(job):
            if stop.is_set() or not ledger.claim(job['job_sha256']):return None
            try:
                raw=generate(job,(ROOT/job['image']['path']).read_bytes(),MIME_TYPES[job['image']['format']],
                    ledger,limiter,stop,observation=contract.for_job(job) if hasattr(contract,'for_job') else contract,
                    folder=RUN,halt_on_individual_failure=False)
                return job,finish(job,raw,ledger),(raw or {}).get('elapsed_ms')
            except StopRun as error:stop.set();return job,{'stage':'stop','issues':[str(error)]},None
            except Exception as error:
                stop.set();result={'stage':'execution_error','issues':[type(error).__name__]}
                ledger.finish_job(job['job_sha256'],'execution_error',result);return job,result,None
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            while not stop.is_set() or active:
                if (RUN/'STOP').exists():stop.set();reason='stop_file_present'
                while not stop.is_set() and len(active)<workers and (limit is None or scheduled<limit):
                    job=next(iterator,None)
                    if job is None:break
                    state=ledger.status(job['job_sha256'])
                    if state not in ('pending','counted'):continue
                    if quality.cohort(job) in quality.isolated:
                        ledger.finish_job(job['job_sha256'],'unattempted_cohort_quarantine',{'reason':quality.isolated[quality.cohort(job)]});continue
                    active.add(pool.submit(task,job));scheduled+=1
                if not active:break
                done,active=wait(active,timeout=1,return_when=FIRST_COMPLETED)
                for future in done:
                    item=future.result()
                    if not item:continue
                    job,result,duration=item;completed+=1
                    if duration is not None:elapsed.append(duration)
                    quality.record(job,result)
                    if result['stage'] in ('stop','execution_error'):reason=result['issues'][0];stop.set()
                    if quality.reason:reason=quality.reason;stop.set()
                total=before['expanded']['generation_attempts']+completed
                p95=sorted(elapsed)[int((len(elapsed)-1)*.95)] if elapsed else None
                target=MAX_WORKERS if total>=SECOND_RAMP else MIDDLE_WORKERS if total>=FIRST_RAMP else INITIAL_WORKERS
                if target>workers and p95 is not None and p95<MAX_P95_MS and not limiter.rate_events and not quality.reason:
                    ramps.append({'at':now(),'completed':total,'from':workers,'to':target,'p95_ms':p95});workers=target
                if time.monotonic()-last>=PROGRESS:
                    status={'at':now(),'elapsed_seconds':time.monotonic()-clock,'workers':workers,
                        **ledger.stats(),'quality':quality.state()}
                    save(RUN/'progress.json',status);print(json.dumps(status,ensure_ascii=False),flush=True);last=time.monotonic()
        report={'started_at':started,'finished_at':now(),'elapsed_seconds':time.monotonic()-clock,
            'before':before,'after':ledger.stats(),'quality':quality.state(),'ramps':ramps,
            'rate_events':limiter.rate_events,'stop_reason':reason,
            'status':'stopped' if stop.is_set() else 'selected_processed','limit':limit}
        save(RUN/'runs'/(started.replace(':','-')+'.json'),report);save(RUN/'latest-run.json',report)
        if stop.is_set():save(RUN/'STOP',report)
        print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    if args.check_only:
        a,j,f=prepare();print(json.dumps({'ready':len(j),'limits':a['limits'],'new_calls':0}))
    else:run(args.limit)
