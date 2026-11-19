"""Real M5 HTTP audit against isolated gateway; AI calls must remain unchanged."""
import json,time,sys,os
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx,numpy as np,redis
import m4_audit_env as env
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m5'
BASE=os.environ.get('M5_AUDIT_BASE','http://127.0.0.1:8008')
R=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
PREFIX='m4-live-20261116:'
def counts():return {p:int(R.get(PREFIX+'metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
def main():
    label=sys.argv[1];target=DEST/(label+'.json');assert not target.exists()
    result={'kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'before':counts(),'cases':{}}
    def save():target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    result['health']=env.ready(BASE+'/health')
    with httpx.Client(timeout=12,trust_env=False) as client:
        def call(name,path,payload,status=200):
            started=time.perf_counter();response=client.post(BASE+path,json=payload);body=response.json()
            result['cases'][name]={'status':response.status_code,'ms':(time.perf_counter()-started)*1000,'body':body};save()
            assert response.status_code==status,(name,response.status_code,body.get('error'))
            assert body['request_id'] and body['catalog_version']=='v20261116-0441' and body['trace']
            return body
        for budget in (150000,200000,300000,500000):
            body=call(str(budget),'/api/budget-set',{'user_id':'m5-audit','budget':budget,'set_count':3})
            for outfit in body['sets']:
                assert sum(r['price'] for r in outfit)<=budget
                assert all(not set(r['curation_reasons'])&{'bundle','category_mismatch'} for r in outfit)
            print(budget,len(body['sets']),flush=True)
        base=result['cases']['200000']['body'];assert len(base['sets'])==3
        anchor=base['sets'][0][0]['item_id'];price=base['sets'][0][0]['price']
        fixed=call('anchor','/api/budget-set',{'user_id':'m5-anchor','budget':200000,'set_count':3,'anchor_item_id':anchor})
        assert fixed['sets'] and all(any(r['item_id']==anchor and r['locked'] for r in s) for s in fixed['sets'])
        short=call('shortfall','/api/budget-set',{'user_id':'m5-short','budget':price-1,'anchor_item_id':anchor})
        assert short['sets']==[] and short['budget_shortfall']['min_required']>price-1
        ids=[r['item_id'] for r in base['sets'][0]]
        payload={'user_id':'m5-audit','budget':200000,'item_ids':ids,'swap_slot':'bottom'}
        swapped=call('swap','/api/outfit/swap',payload)
        assert swapped['alternatives'] and all(r['set_total_price']<=200000 and r['item_id'] not in ids for r in swapped['alternatives'])
        seen=[]
        for i in range(20):
            more=call('swap_page_'+str(i),'/api/outfit/swap',{**payload,'exclude_item_ids':seen,'limit':50})
            assert not set(seen)&{r['item_id'] for r in more['alternatives']}
            seen.extend(r['item_id'] for r in more['alternatives'])
            if not more['alternatives']:break
        assert not more['alternatives'] and more['empty_reason']=='no_candidates'
        call('too_few','/api/budget-set',{'user_id':'m5-few','budget':1},400)
        query=call('query_ai_denied','/api/budget-set',{'user_id':'m5-query','budget':200000,'query':'차분하고 단정한 분위기의 셔츠'})
        assert all(t.get('ai_allowed') is not True for t in query['trace'])
        # No recommendation-result cache is used by outfit requests. Record every
        # sample and preserve failures rather than choosing a fast subset.
        timings=[]
        for i in range(55):
            b=call('latency_'+str(i),'/api/budget-set',{'user_id':'m5-latency','budget':200000})
            if i>=5:timings.append(result['cases']['latency_'+str(i)]['ms'])
        result['latency']={'n':50,'warmup':5,'concurrency':1,'query':None,'cache':'no outfit result cache; feature/pool writes and rec fit intermediary cache normal',
            'p50':float(np.percentile(timings,50)),'p95':float(np.percentile(timings,95)),'max':max(timings),'samples':timings}
    result['after']=counts();assert result['before']==result['after'];result['passed']=True;save()
    print(json.dumps({'passed':True,'latency':result['latency'],'counters':result['after']}))
if __name__=='__main__':main()
