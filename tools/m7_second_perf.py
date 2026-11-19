"""Matched CT-local workers, fresh namespaces, immutable raw timings, AI OFF."""
import json,os,subprocess,sys,time,threading
from pathlib import Path
from uuid import uuid4
import httpx
from ct_pipeline.eval_runner import port,ROOT,READY_SECONDS
from evaluation.collector import Collector,write_json
from evaluation.benchmark import measure
from common.operator_client import OperatorClient
LABEL=sys.argv[1]
PROFILE=LABEL=='profile'
SAMPLE_COUNT=5 if PROFILE else 100
FOLDER=ROOT/'evaluation/reports/m7_followup2'/LABEL
def main():
    FOLDER.mkdir(exist_ok=False)
    identity=uuid4().hex;namespace='m7-second:'+identity+':'
    env={**os.environ,'AI_DISABLED':'1','REDIS_KEY_PREFIX':namespace,'DATA_DIR':str(ROOT/'data'),'PROFILE_DIR':str(FOLDER)}
    ports=[port() for _ in range(3)];urls=[f'http://127.0.0.1:{p}' for p in ports]
    env.update(SEARCH_ENGINE_URL=urls[1],REC_MODELS_URL=urls[2])
    workers=[];logs=[];stop=threading.Event();resources=[];dashboard=[];c=None;before=None
    def observe():
        with httpx.Client(timeout=15,trust_env=False) as client:
            while not stop.is_set():
                resources.append({'at':time.time(),'loadavg':Path('/proc/loadavg').read_text().strip(),
                    'meminfo':Path('/proc/meminfo').read_text().splitlines()[:5]})
                stop.wait(1)
    def poll_dashboard():
        client=OperatorClient()
        paths=['/api/personas','/api/admin/stats','/api/admin/events/recent','/api/admin/bandit/top']
        while not stop.is_set():
            for path in paths:
                if stop.is_set():break
                r=client.call(path);dashboard.append({'at':time.time(),'path':path,'status':r['status'],'ms':r['http_ms'],'trace':r['body'].get('trace')})
            stop.wait(5)
        client.close()
    threads=[]
    try:
        for module,p in zip(('evaluation.local_gateway','search_engine.app','rec_models.app'),ports):
            log=(FOLDER/(module+'.log')).open('x');logs.append(log)
            command=([sys.executable,'-B','-m','evaluation.profile_worker',module,str(p)] if PROFILE else [sys.executable,'-B','-m','uvicorn',module+':app','--host','127.0.0.1','--port',str(p)])
            workers.append(subprocess.Popen(command,env=env,stdout=log,stderr=log))
        with httpx.Client(timeout=3,trust_env=False) as client:
            for url in urls:
                until=time.monotonic()+READY_SECONDS
                while time.monotonic()<until:
                    try:
                        if client.get(url+'/health').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.5)
                else:raise RuntimeError('worker not ready')
        version=(ROOT/'data/index/current').read_text().strip()
        c=Collector(FOLDER,version,*urls,os.environ['REDIS_URL'],namespace)
        health=c.check_off();before=c.counters();assert before['available']
        # Same fixed published item IDs and warm swap pool as the previous failed run.
        swap={'user_id':'m6-outfit','budget':150000,'item_ids':['3269419','1327522','5662152'],'swap_slot':'bottom'}
        c.call('gateway','/api/budget-set',{'user_id':'m6-outfit','budget':150000})
        for fn in ([observe,poll_dashboard] if 'normal' in LABEL else [observe]):
            t=threading.Thread(target=fn);t.start();threads.append(t)
        results=measure(c,swap,samples=SAMPLE_COUNT,conditions=('personalized_search','swap'))
        if PROFILE:
            for i in range(5):c.call('gateway','/api/budget-set',{'user_id':'m6-latency-outfit-'+str(i),'budget':200000},phase='profile_outfit',allow_failure=True)
        if LABEL.endswith('_final'):
            c.call('gateway','/api/search',{'query':'검정 와이드 슬랙스','top_k':50},phase='shared_transport_smoke',allow_failure=True)
            c.call('gateway','/api/recommend',{'user_id':'m7-transport-smoke','top_n':50},'GET',phase='shared_transport_smoke',allow_failure=True)
        after=c.counters();assert after['available']
        write_json(FOLDER/'metadata.json',{'completed':True,'catalog_version':version,'namespace':namespace,'health':health,
            'ai_before':before,'ai_after':after,'ai_delta':{k:after['values'][k]-v for k,v in before['values'].items()},
            'path':'CT container evaluator -> 3 loopback workers; same container, no CPU/memory limit',
            'normal_observation':'normal' in LABEL,'dashboard_query_interval_sec':5 if 'normal' in LABEL else None,
            'workers':[{ 'pid':w.pid,'port':p} for w,p in zip(workers,ports)],'requests':c.requests,'profile_enabled':PROFILE,'samples':SAMPLE_COUNT,'warmup':5,'ready_before_measurement':True})
    except Exception as error:
        write_json(FOLDER/'failure.json',{'type':type(error).__name__,'message':str(error),'completed':False,
            'ai_before':before,'ai_after':c.counters() if c else None})
        raise
    finally:
        stop.set()
        for t in threads:t.join(timeout=30)
        write_json(FOLDER/'resources.json',resources);write_json(FOLDER/'dashboard_queries.json',dashboard)
        if c:c.close()
        for w in workers:w.terminate()
        for w in workers:
            try:w.wait(timeout=10)
            except subprocess.TimeoutExpired:w.kill();w.wait()
        for log in logs:log.close()
if __name__=='__main__':main()
