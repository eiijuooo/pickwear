"""One approved remaining search; original persistent budget markers reused."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import httpx
import verify_policy_ai as base

RESULTS=Path('/evidence')
MARKERS=Path('/prior-evidence')
QUERY='검정 셔츠 조용하고 가지런한 인상을 전하고 싶어요'


def execute():
    assert os.environ['REDIS_KEY_PREFIX']==base.NAMESPACE
    assert len(list(MARKERS.glob('attempt-generation-*.json')))==3
    assert len(list(MARKERS.glob('attempt-embedding-*.json')))==1
    current=base.counters()['values']
    assert current['ai:run:local-use-20261117:generation']==12
    assert current['ai:run:local-use-20261117:embedding']==1
    base.OUT=RESULTS;base.QUERY=QUERY
    base.preflight()
    children=[]
    try:
        for role in ('search','gateway'):
            log=(RESULTS/(role+'.log')).open('x',encoding='utf-8')
            children.append(subprocess.Popen([sys.executable,__file__,'serve',role],stdout=log,stderr=log))
        with httpx.Client(timeout=8,trust_env=False) as client:
            for port in (18102,18100):
                for _ in range(90):
                    try:
                        r=client.get(f'http://127.0.0.1:{port}/health')
                        if r.status_code==200:
                            base.save('health-'+str(port),r.json());break
                    except httpx.TransportError:pass
                    time.sleep(1)
                else:raise RuntimeError('readiness failure; do not call provider')
            def request(name):
                before=base.counters();start=time.perf_counter()
                try:
                    r=client.post('http://127.0.0.1:18100/api/search',json={'query':QUERY,'top_k':5})
                    value={'status':r.status_code,'body':r.json()}
                except Exception as e:value={'status':None,'error_type':type(e).__name__}
                value.update(elapsed_ms=(time.perf_counter()-start)*1000,before=before,after=base.counters())
                base.save(name,value);return value
            result=request('search')
            records=result.get('body',{}).get('ai',{}).get('records',[])
            if len(records)==2 and all(r['status']=='ok' for r in records):
                cached=request('search-cache')
                assert cached['after']['values']==result['after']['values']
                assert all(r['status']=='cache' for r in cached['body']['ai']['records'])
    finally:
        # Allow bounded outstanding transport cleanup without another request.
        time.sleep(1)
        for child in children:child.terminate()
        for child in children:child.wait(timeout=15)
        base.save('after',base.counters())


if __name__=='__main__':
    if sys.argv[1]=='serve':
        base.OUT=MARKERS
        base.serve(sys.argv[2])
    else:execute()
