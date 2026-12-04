"""No calls without a specific approval file. No publication or production writes."""
import argparse
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import hashlib
import io
import json
import msvcrt
import threading
import time
from datetime import datetime,timezone
from PIL import Image
from common.style_artifact import digest
from common.style_policy import policy
from tools.style_integration.observation import validate
from tools.railway_quality.paths import client as image_client
from .common.ai_gateway import generate, metadata
from .checkpoint import Ledger, RateLimiter, StopRun
from .execution_control import PaidRateLimiter,PILOT_SIZE,gate_full_run
from tools.style_integration.observation import prompt,schema,VERSION as CONTRACT
from .paths import ROOT, OUT, read, save, sha

MAX_IMAGE_BYTES=10*1024*1024
MAX_BAD_STREAK=2
PROGRESS_SECONDS=30


def approved(plan,approval,queue_hash):
    if (approval.get('approved') is not True or not approval.get('approval_reference')
            or approval.get('plan_sha256')!=digest(plan) or plan['queue_sha256']!=queue_hash
            or approval.get('limits')!=plan['limits']):raise StopRun('explicit_matching_paid_approval_required')
    if plan['policy_sha256']!=digest(policy()):raise StopRun('observation_policy_changed')


def input_image(job,stop,image_rate,provider_client=None):
    key=job['item_id'];directory=OUT/'full-labeling/inputs';directory.mkdir(parents=True,exist_ok=True)
    path=directory/(key+'.image')
    if not path.exists():
        if not image_rate.wait(0,stop):raise StopRun('stopped')
        with (nullcontext(provider_client) if provider_client is not None else image_client()) as c:
            response=c.get('/api/images/'+key,params={'size':'original'})
            if response.status_code!=200:raise ValueError('image_http_'+str(response.status_code))
            body=response.content
        if len(body)>MAX_IMAGE_BYTES:raise ValueError('image_size_limit')
        if hashlib.sha256(body).hexdigest()!=job['image']['sha256']:raise ValueError('image_fingerprint_changed')
        path.write_bytes(body)
    body=path.read_bytes()
    if sha(path)!=job['image']['sha256']:raise ValueError('cached_image_fingerprint_changed')
    with Image.open(io.BytesIO(body)) as image:
        image.verify();mime=Image.MIME.get(image.format)
    if mime not in ('image/jpeg','image/png','image/webp'):raise ValueError('unsupported_image_format')
    return body,mime


def finish_record(job,record,ledger):
    if not record:return False
    result=validate(record.get('value'),record['binding'],job['binding']) if record.get('status')=='ok' else {
        'valid':False,'publication':'hold','issues':[record.get('status','provider_failure')]}
    # Validity is contract validity, never visual accuracy or human review.
    result.update(item_id=job['item_id'],human_status='unreviewed',operating_published=False)
    save(OUT/'full-labeling/validation'/(job['job_sha256']+'.json'),result)
    state=result.get('classification',{}).get('state')
    status=('classified_'+state if result['valid'] and state else
        'parse_failure' if record.get('status') in ('invalid_json','incomplete_output') else 'contract_failure')
    ledger.finish_job(job['job_sha256'],status,result)
    return result['valid']


def execute(plan,queue,approval,pilot=False):
    approved(plan,approval,sha(OUT/'label-queue.jsonl'))
    if len(queue)!=plan['limits']['max_generation_attempts']:raise StopRun('approved_queue_count_changed')
    for job in queue:
        if job['binding']['prompt_sha256']!=hashlib.sha256(prompt(job['category_l1']).encode()).hexdigest():
            raise StopRun('prompt_changed')
        if job['binding']['contract_version']!=CONTRACT or digest(job['binding'])!=job['job_sha256']:
            raise StopRun('job_binding_changed')
    folder=OUT/'full-labeling';folder.mkdir(exist_ok=True)
    if not pilot:gate_full_run(folder,digest(plan),plan['queue_sha256'])
    with (folder/'runner.lock').open('a+b') as lock:
        if lock.tell()==0:lock.write(b'0');lock.flush()
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise StopRun('another_label_runner_is_active') from None
        try:run_locked(plan,queue,pilot=pilot)
        finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def run_locked(plan,queue,pilot=False):
    folder=OUT/'full-labeling'
    if (folder/'STOP').exists():raise StopRun('stop_file_present')
    verified=metadata(folder/'model-metadata.json')
    if verified['version']!=plan['model_version']:raise StopRun('provider_model_version_changed')
    ledger=Ledger(folder/'execution.sqlite3',plan,digest(plan));ledger.initialize(queue)
    limiter=PaidRateLimiter(plan['limits']['aggregate_http_rpm'],plan['limits']['input_tpm'],folder/'rate-state.json')
    image_rate=RateLimiter(60,1);stop=threading.Event()
    started=datetime.now(timezone.utc).isoformat();start_clock=time.monotonic()
    run_path=folder/'runs'/(started.replace(':','-')+'.json')
    run={'started_at':started,'pilot':pilot,'queue_sha256':plan['queue_sha256'],'plan_sha256':digest(plan),
        'schema_sha256':digest(schema()),'contract':CONTRACT,'model_version':verified['version'],
        'provider_sdk':'direct HTTPX REST; HTTPTransport retries=0','status':'running'}
    save(run_path,run)
    def task(job):
        if not ledger.claim(job['job_sha256']):return None
        phase='image'
        try:
            body,mime=input_image(job,stop,image_rate)
            phase='provider'
            record=generate(job,body,mime,ledger,limiter,stop)
            if record and (record.get('rate_limited') or record.get('status')=='rate_limited'):return None
            if record and record.get('status') in ('ok','invalid_json','incomplete_output'):return finish_record(job,record,ledger)
            return False
        except StopRun:stop.set();return False
        except (ValueError,OSError) as error:
            ledger.finish_job(job['job_sha256'],'image_or_binding_hold' if phase=='image' else 'provider_parse_hold',
                {'type':type(error).__name__,'reason':str(error) if phase=='image' else 'raw_response_preserved'})
            if phase!='image':stop.set()
            return False
        except Exception as error:
            # Never erase a reservation or silently retry an uncertain attempt.
            ledger.finish_job(job['job_sha256'],'execution_error',{'type':type(error).__name__});stop.set();return False
    bad=0;iterator=iter(queue[:PILOT_SIZE] if pilot else queue);active=set();last_progress=0
    with ThreadPoolExecutor(max_workers=plan['limits']['workers']) as pool:
        while not stop.is_set() or active:
            if (folder/'STOP').exists():stop.set()
            while not stop.is_set() and len(active)<plan['limits']['workers']:
                job=next(iterator,None)
                if job is None:break
                active.add(pool.submit(task,job))
            if not active:break
            done,active=wait(active,return_when=FIRST_COMPLETED)
            for future in done:
                ok=future.result()
                if ok is not None:bad=0 if ok else bad+1
                if bad>=MAX_BAD_STREAK:stop.set()
            save(folder/'checkpoint.json',ledger.stats())
            elapsed=time.monotonic()-start_clock
            if elapsed-last_progress>=PROGRESS_SECONDS:
                print(json.dumps({'elapsed_seconds':round(elapsed,1),'pilot':pilot,**ledger.stats()},ensure_ascii=False),flush=True)
                last_progress=elapsed
            if (folder/'STOP').exists():stop.set()
    save(folder/'checkpoint.json',ledger.stats())
    save(run_path,run|{'finished_at':datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds':time.monotonic()-start_clock,'status':'stopped' if stop.is_set() else 'finished_scope',
        'stats':ledger.stats()})
    print(json.dumps(ledger.stats(),ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--approval');parser.add_argument('--execute',action='store_true')
    parser.add_argument('--pilot',action='store_true')
    args=parser.parse_args();plan=read(OUT/'labeling-plan.json')
    queue=[json.loads(line) for line in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()]
    if not args.execute:
        print(json.dumps({'mode':'dry-run-only','jobs':len(queue),'plan_sha256':digest(plan),
            'approval':False,'provider_calls':0,'limits':plan['limits']},ensure_ascii=False));return
    if not args.approval:raise StopRun('approval_file_required')
    execute(plan,queue,read(__import__('pathlib').Path(args.approval)),pilot=args.pilot)


if __name__=='__main__':main()
