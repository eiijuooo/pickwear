"""Sequential HTTP timing, no simultaneous build/test work; isolated audit services."""
from datetime import datetime,timezone
import json
from pathlib import Path
import time
from uuid import uuid4
import httpx
import numpy as np
from m4_audit_env import docker,ready

REPORT=Path(__file__).resolve().parents[1]/'evaluation/reports/m4_latency.json'
BASE='http://127.0.0.1:8004'
N=30
WARMUP=5
result={'started_utc':datetime.now(timezone.utc).isoformat(),'ai_disabled':1,'concurrency':1,'samples_per_condition':N,'warmup_per_condition':WARMUP,'conditions':{}}


def main():
    user='latency-'+uuid4().hex;sequence=0
    with httpx.Client(timeout=12,trust_env=False) as client:
        def request(kind):
            nonlocal sequence
            sequence+=1
            if kind in ('recommend_miss','redis_outage'):
                method,path,kwargs='GET','/api/recommend',{'params':{'user_id':user+str(sequence),'top_n':12}}
            elif kind=='recommend_hit':method,path,kwargs='GET','/api/recommend',{'params':{'user_id':user,'top_n':12}}
            else:
                path='/api/search' if kind=='search' else '/api/personalized-search'
                payload={'query':'검정 와이드 슬랙스','top_k':12}
                if kind!='search':payload['user_id']=user
                method,kwargs='POST',{'json':payload}
            start=time.perf_counter();response=client.request(method,BASE+path,**kwargs);ms=(time.perf_counter()-start)*1000
            assert response.status_code==200
            body=response.json();assert body.get('ai',{}).get('provider_calls',0)==0
            return {'ms':ms,'request_id':body['request_id'],'cache_hit':body.get('cache_hit'),
                    'degraded':body['degraded'],'trace':body['trace']}
        def measure(kind):
            warmup=[request(kind) for _ in range(WARMUP)]
            rows=[request(kind) for _ in range(N)];values=[r['ms'] for r in rows]
            result['conditions'][kind]={'p50_ms':float(np.percentile(values,50)),'p95_ms':float(np.percentile(values,95)),
                'max_ms':max(values),'warmup':warmup,'samples':rows}
            REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        for kind in ('recommend_miss','recommend_hit','search','personalized'):measure(kind)
        docker('pause','m4-audit-redis')
        try:
            result['redis_first_detection']=request('redis_outage');measure('redis_outage')
        finally:docker('unpause','m4-audit-redis');ready(BASE+'/health')
        result['ended_utc']=datetime.now(timezone.utc).isoformat()
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:{f:row[f] for f in ('p50_ms','p95_ms','max_ms')} for k,row in result['conditions'].items()}))


if __name__=='__main__':main()
