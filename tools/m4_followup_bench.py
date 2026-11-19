"""100+ sequential AI OFF requests per condition, preserving cumulative counters."""
import argparse,json,os,platform,time
from datetime import datetime,timezone
from pathlib import Path
import httpx,numpy as np,redis
from m4_audit_env import docker

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'evaluation/reports/m4_followup'
QUERIES=('검정 와이드 슬랙스','여름 반팔 티셔츠','검정 후드')
WARMUP=5


def stats(values):return {'p50_ms':float(np.percentile(values,50)),'p95_ms':float(np.percentile(values,95)),'max_ms':max(values)}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('label');parser.add_argument('--n',type=int,default=100);args=parser.parse_args()
    path=OUT/(args.label+'_http.json')
    if path.exists():raise RuntimeError('Do not overwrite prior measurements')
    r=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
    def ai():return {p:int(r.get('m4:metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
    result={'started_utc':datetime.now(timezone.utc).isoformat(),'endpoint':'http://127.0.0.1:8004','label':args.label,
        'n':args.n,'warmup':WARMUP,'concurrency':1,'platform':platform.platform(),'logical_cpus':os.cpu_count(),
        'ai_before':ai(),'resources_before':docker('stats','--no-stream','--format','{{json .}}').splitlines(),'conditions':{}}
    with httpx.Client(timeout=12,trust_env=False) as client:
        result['health']=client.get('http://127.0.0.1:8004/health').json()
        for condition in ('recommend_miss','search','personalized'):
            rows=[];warm=[]
            for i in range(-WARMUP,args.n):
                user='followup-bench-'+str(i)
                r.incr('m4:user:'+user+':feature_version') # new cache generation; no stats/features reset
                if condition=='recommend_miss':
                    method,url,kwargs='GET','/api/recommend',{'params':{'user_id':user,'top_n':12}}
                else:
                    payload={'query':QUERIES[i%len(QUERIES)],'top_k':12}
                    if condition=='personalized':payload['user_id']=user
                    method,url,kwargs='POST','/api/search' if condition=='search' else '/api/personalized-search',{'json':payload}
                start=time.perf_counter();response=client.request(method,'http://127.0.0.1:8004'+url,**kwargs);elapsed=(time.perf_counter()-start)*1000
                body=response.json()
                assert response.status_code==200,(response.status_code,body.get('error'))
                assert body.get('ai',{}).get('provider_calls',0)==0
                if condition=='recommend_miss':assert body['cache_hit'] is False
                record={'request_id':body['request_id'],'catalog_version':body['catalog_version'],'ms':elapsed,
                    'response_bytes':len(response.content),'server_timing':response.headers.get('server-timing'),
                    'cache_hit':body.get('cache_hit'),'trace':body['trace'],'degraded':body['degraded'],
                    'result_ids':[v['item_id'] for v in body.get('recommendations',body.get('personalized_results',body.get('results',[])))],
                    'scores':[v.get('combined_score',v.get('raw_score',v.get('score'))) for v in body.get('recommendations',body.get('personalized_results',body.get('results',[])))]}
                (rows if i>=0 else warm).append(record)
            result['conditions'][condition]={'summary':stats([row['ms'] for row in rows]),'samples':rows,'warmup_samples':warm}
            path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(condition,json.dumps(result['conditions'][condition]['summary']),flush=True)
    result['ai_after']=ai();assert result['ai_before']==result['ai_after']
    result['ended_utc']=datetime.now(timezone.utc).isoformat();result['resources_after']=docker('stats','--no-stream','--format','{{json .}}').splitlines()
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
