"""Matched HTTP comparisons. Uses M6 collector/percentile method; keeps all failures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import base64
import json
from pathlib import Path
import sys
from time import perf_counter,sleep
import httpx
import redis
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.collector import Collector,write_json
from evaluation.benchmark import measure,SAMPLES,TARGETS
from evaluation.metrics import latency
from evaluation.request_accounting import fallback_flags
OUT=ROOT/'tmp/v1-candidate-validation-20261124'
VERSION='v20261119-2200'
BASE='http://api-gateway:8000' if sys.platform!='win32' else 'http://127.0.0.1:19500'
REDIS='redis://redis:6379/0' if sys.platform!='win32' else 'redis://127.0.0.1:16390/0'


def planned_cases():
    return [
      {'id':'keyword','query':'바지','hard':[],'preference':['pants; top 10 visual garment type']},
      {'id':'conditions','query':'남성 카키 레귤러 바지 6만원 이하','hard':['price <= 60000','men or unisex'],
       'preference':['pants','khaki/olive','regular silhouette; soft attributes are not mandatory filters']},
      {'id':'text-cache','query':'카키 바지 주말 산책','hard':[],
       'preference':['pants','khaki/olive','weekend walk is not proof of outdoor function']},
      {'id':'photo','query':'','image':True,'hard':[],
       'preference':['pants','olive/khaki','straight relaxed leg and patch pockets'],'scope':'existing photo reproduction, not unseen-photo quality'},
      {'id':'combined','query':'카키 바지 주말 산책','image':True,'hard':[],
       'preference':['both text and image used','same garment/color intent']},
    ]


def seed_user(client,prefix,user,persona='value'):
    key=prefix+'user:'+user+':'
    pipe=client.pipeline();pipe.delete(key+'recent_clicks',key+'session_interest',key+'persona_scores')
    pipe.hset(key+'persona_scores',mapping={persona:100});pipe.set(key+'feature_version','1')
    pipe.set(key+'preferences',json.dumps({'target_audience':'men','preferred_fit':'regular'}));pipe.execute()


def collector(folder,prefix):
    search='http://search-engine:8002' if sys.platform!='win32' else 'http://127.0.0.1:19502'
    rec='http://rec-models:8003' if sys.platform!='win32' else 'http://127.0.0.1:19503'
    c=Collector(folder,VERSION,BASE,search,rec,REDIS,prefix)
    if sys.platform=='win32':
        c.urls['gateway']='http://127.0.0.1:19580'
        c.client.auth=httpx.BasicAuth('viewer',dotenv_values(OUT/'private.env')['SITE_PASSWORD'])
    return c


def quality(label):
    folder=OUT/f'quality-{label}';folder.mkdir(exist_ok=False)
    plan=json.loads((OUT/'quality-plan.json').read_text(encoding='utf-8'))
    prefix=label+'-quality:';c=collector(folder,prefix)
    client=c.redis;result={'label':label,'cases':[],'outfits':{},'personalization':{}}
    before=c.counters()
    photo=base64.b64encode((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes()).decode()
    try:
        for case in plan:
            user='quality-'+case['id'];seed_user(client,prefix,user)
            payload={'user_id':user,'query':case['query'],'top_k':12,'target_audience':'men','personalization_weight':.7}
            if case.get('image'):payload['image_base64']=photo
            row=c.call('gateway','/api/personalized-search',payload,allow_failure=True)
            result['cases'].append({'case':case,'response':row})
            print(label,case['id'],row['status'],row['body'].get('search_mode'),flush=True)
            sleep(.1)
        for persona in ['value','quality']:
            user='quality-personalization';seed_user(client,prefix,user,persona)
            row=c.call('gateway','/api/personalized-search',{'user_id':user,'query':'','image_base64':photo,'top_k':12,'target_audience':'men'},allow_failure=True)
            result['personalization'][persona]=row;sleep(.1)
        for kind,extra in [('general',{}),('anchored',{'anchor_item_id':'2383020'})]:
            user='quality-outfit-'+kind;seed_user(client,prefix,user)
            payload={'user_id':user,'budget':200000,'set_count':3,'target_audience':'men',**extra}
            row=c.call('gateway','/api/budget-set',payload,allow_failure=True);result['outfits'][kind]=row
            if row['body'].get('sets'):
                ids=[r['item_id'] for r in row['body']['sets'][0]]
                result['outfits'][kind+'-swap']=c.call('gateway','/api/outfit/swap',{'user_id':user,'budget':200000,'item_ids':ids,'swap_slot':'top','target_audience':'men'},allow_failure=True)
            sleep(.1)
        result['ai_before']=before;result['ai_after']=c.counters()
        write_json(folder/'quality.json',result)
    finally:c.close()


def compact(row):
    return {k:row[k] for k in ['ms','status','error_kind','error_type','response_request_id']}|{
        'degraded':row['body'].get('degraded',[]),'fallback_flags':fallback_flags(row['body']),
        'trace':row['body'].get('trace',[]),'cache_hit':row['body'].get('cache_hit')}


def summarize(rows,target=None):
    result=latency(rows,target if target is not None else float('inf'))
    result.pop('samples',None)
    if target is None:result.update(target=None,status='measured')
    result.update(n=len(rows),http_503=sum(r['status']==503 for r in rows),timeouts=sum(r['error_kind']=='timeout' for r in rows),
        errors=sum(r['status']!=200 or bool(r['error_kind']) for r in rows),
        fallbacks=sum(r.get('fallback_flags',{}).get('fallback',False) for r in rows),
        dependency_fallbacks=sum(r.get('fallback_flags',{}).get('dependency_fallback',False) for r in rows),
        redis_degraded=sum('redis' in r.get('degraded',[]) for r in rows))
    if result['errors']:result['status']='fail'
    return result


def perf(label):
    folder=OUT/f'perf-{label}';folder.mkdir(exist_ok=False);prefix=label+'-perf:';c=collector(folder,prefix)
    try:
        health=c.check_off();before=c.counters()
        # Separate cold first request from M6's five warmups and 100 measured calls.
        first={}
        for name,path,payload,method in [
            ('recommend','/api/recommend',{'user_id':'first','top_n':50},'GET'),
            ('search','/api/search',{'query':'검정 와이드 슬랙스','top_k':50},'POST'),
            ('personalized_search','/api/personalized-search',{'user_id':'first','query':'검정 와이드 슬랙스','top_k':50},'POST'),
            ('outfit','/api/budget-set',{'user_id':'first','budget':200000},'POST')]:
            first[name]=compact(c.call('gateway',path,payload,method,phase='cold-first',allow_failure=True))
        outfit=c.call('gateway','/api/budget-set',{'user_id':'swap-user','budget':200000},phase='swap-prepare',allow_failure=True)
        ids=[x['item_id'] for x in outfit['body']['sets'][0]]
        swap={'user_id':'swap-user','budget':200000,'item_ids':ids,'swap_slot':'top'}
        first['swap']=compact(c.call('gateway','/api/outfit/swap',swap,phase='cold-first',allow_failure=True))
        standard=measure(c,swap)
        extra={'cold_first':first}
        rows=[];first_hit=c.call('gateway','/api/recommend',{'user_id':'cache-hit','top_n':50},'GET',phase='cache-seed',allow_failure=True)
        for _ in range(SAMPLES):rows.append(compact(c.call('gateway','/api/recommend',{'user_id':'cache-hit','top_n':50},'GET',phase='recommend-hit',allow_failure=True)))
        extra['recommend_hit']={'summary':summarize(rows,200),'samples':rows,'seed':compact(first_hit)}
        rows=[];user='save-refresh';seed_user(c.redis,prefix,user)
        for i in range(SAMPLES):
            start=perf_counter();save=c.call('gateway','/api/onboarding/select',{'user_id':user,'persona_scores':{'value' if i%2 else 'quality':100}},phase='save-refresh',allow_failure=True)
            refresh=c.call('gateway','/api/personalized-search',{'user_id':user,'query':'바지','top_k':12},phase='save-refresh',allow_failure=True)
            row=compact(refresh);row.update(ms=(perf_counter()-start)*1000,save=compact(save))
            if save['status']!=200:row['status']=save['status']
            rows.append(row)
        extra['save_refresh']={'summary':summarize(rows),'samples':rows}
        write_json(folder/'extra.json',extra)
        write_json(folder/'metadata.json',{'health':health,'ai_before':before,'ai_after':c.counters(),'samples':SAMPLES,
            'transport':'Linux evaluator container -> separate role containers','prefix':prefix,'first_separated':True})
    finally:c.close()
    concurrent(label)


def concurrent(label):
    folder=OUT/f'concurrent-{label}';folder.mkdir(exist_ok=False);prefix=label+'-perf:'
    clients=[]
    for i in range(3):
        (folder/f'client-{i}').mkdir();clients.append(collector(folder/f'client-{i}',prefix))
    results={name:[] for name in ('search','save','outfit')}
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            for i in range(SAMPLES):
                user=f'concurrent-{i}';seed_user(clients[0].redis,prefix,user)
                calls=[('/api/personalized-search',{'user_id':user,'query':'바지','top_k':12}),
                       ('/api/onboarding/select',{'user_id':user,'persona_scores':{'quality':100}}),
                       ('/api/budget-set',{'user_id':user,'budget':200000})]
                futures=[pool.submit(c.call,'gateway',path,payload,phase='concurrent',allow_failure=True) for c,(path,payload) in zip(clients,calls)]
                for name,f in zip(results,futures):results[name].append(compact(f.result()))
        write_json(folder/'concurrent.json',{k:{'summary':summarize(v,{'search':200,'outfit':500}.get(k)),'samples':v} for k,v in results.items()})
    finally:
        for c in clients:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['plan','quality','perf']);p.add_argument('--label',default='candidate');a=p.parse_args()
    if a.action=='plan':write_json(OUT/'quality-plan.json',planned_cases())
    else:{'quality':quality,'perf':perf}[a.action](a.label)
