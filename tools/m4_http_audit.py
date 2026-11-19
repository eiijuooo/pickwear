"""Actual HTTP checks against isolated M4 containers, preserving all counters."""
import base64
from datetime import datetime,timezone
import io
import json
from pathlib import Path
import time
from uuid import uuid4
import httpx
import numpy as np
from PIL import Image
import redis
import pyarrow.parquet as pq
from m4_audit_env import docker,launch,ready

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'evaluation/reports/m4_http_audit.json'
BASE='http://127.0.0.1:8004'
VERSION=(ROOT/'data/index/current').read_text().strip()
CLIENT=httpx.Client(timeout=12,trust_env=False)
R=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
USER='audit-'+uuid4().hex
RESULT={'started_utc':datetime.now(timezone.utc).isoformat(),'user_id':USER,'catalog_version':VERSION,'checks':{},'responses':{},'latency':{}}


def save():REPORT.write_text(json.dumps(RESULT,ensure_ascii=False,indent=2),encoding='utf-8')
def check(name,value):
    RESULT['checks'][name]=bool(value);save()
    if not value:raise AssertionError(name)
def counters():return {p:int(R.get('m4:metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
def call(method,path,payload=None,status=200,label=None,base=BASE):
    start=time.perf_counter();response=CLIENT.request(method,base+path,json=payload);elapsed=(time.perf_counter()-start)*1000
    if response.status_code!=status:
        RESULT['unexpected']={'path':path,'expected':status,'actual':response.status_code,'body':response.text[:2000]};save()
        raise AssertionError(str(RESULT['unexpected']))
    if response.headers.get('content-type','').startswith('image/'):
        assert response.headers['x-catalog-version']==VERSION and response.headers['x-request-id']
        trace=json.loads(base64.urlsafe_b64decode(response.headers['x-trace']));assert trace
        body={'bytes':len(response.content),'trace':trace,'cache_control':response.headers['cache-control']}
    else:
        body=response.json();assert body['catalog_version']==VERSION and body['request_id'] and isinstance(body['trace'],list)
    if label:RESULT['responses'][label]={'status':response.status_code,'ms':elapsed,'body':body};save()
    return body,elapsed
def recommendations(user=USER,**params):
    return call('GET','/api/recommend?'+str(httpx.QueryParams({'user_id':user,'top_n':12,**params})))
def event(kind,item=None,token=None,reference=None):
    return call('POST','/api/events',{'user_id':USER,'event_type':kind,'item_id':item,'event_id':token or uuid4().hex,
                'query':'검정 슬랙스' if kind=='search' else None,'request_id':reference},label='event_'+kind)[0]
def ids(body):return [r['item_id'] for r in body['recommendations']]
def latency(name,request,n=20):
    values=[request(i)[1] for i in range(n)]
    RESULT['latency'][name]={'n':n,'p50_ms':float(np.percentile(values,50)),'p95_ms':float(np.percentile(values,95)),
                             'max_ms':max(values),'samples_ms':values};save()


def healthy():
    RESULT['ai_before']=counters()
    health,_=call('GET','/health',label='health');check('health_counts',health['counts']=={'all_items':10410,'service_items':10246,'index_items':10229,'service_without_embedding':17})
    personas,_=call('GET','/api/personas',label='personas');check('registry_dynamic',len(personas['personas'])==6)
    default,_=call('GET','/api/features/'+USER,label='default_features')
    check('default_not_persisted',default['persona_source']=='default' and not R.exists('m4:user:'+USER+':persona_scores'))
    onboarding,_=call('POST','/api/onboarding',{'user_id':USER,'target_audience':'all','fit_pref':'regular','color_pref':'neutral',
        'price_pref':'low','newness_pref':'basic'},label='onboarding')
    check('onboarding_rule_exact',onboarding['persona_scores']['practical']==33 and onboarding['persona_scores']['basic']==38 and onboarding['persona_scores']['value']==29)
    call('POST','/api/onboarding/select',{'user_id':USER,'persona_scores':onboarding['persona_scores']},label='select')
    before_global=int(R.get('m4:bandit:global:impressions') or 0)
    before,_=recommendations();cached,_=recommendations()
    RESULT['responses']['before_clicks']=before;RESULT['responses']['cache_hit']=cached
    check('cache_fresh_request_and_trace',not before['cache_hit'] and cached['cache_hit'] and before['request_id']!=cached['request_id'] and not any(t['stage'].startswith('R') for t in cached['trace']))
    check('impressions_miss_hit_once',int(R.get('m4:bandit:global:impressions'))-before_global==len(ids(before))+len(ids(cached)))
    clicked=ids(before)[:3]
    for item in clicked:event('click',item,reference=before['request_id'])
    after,_=recommendations();RESULT['responses']['after_clicks']=after
    check('three_clicks_change_recommendations',ids(before)!=ids(after) and not set(clicked).intersection(ids(after)) and not after['cache_hit'] and after['feature_version']==before['feature_version']+3)
    sample=ids(after)[0];old=R.hgetall('m4:bandit:item:'+sample)
    history=[]
    for kind,reward in (('view',.05),('cart',2),('purchase',4),('outfit_pick',2),('search',0),('image_error',0)):
        version=int(R.get('m4:user:'+USER+':feature_version'));oldreward=float(R.hget('m4:bandit:item:'+sample,'reward') or 0)
        token=uuid4().hex;record=event(kind,sample if kind!='search' else None,token,after['request_id'])
        duplicate=event(kind,sample if kind!='search' else None,token,after['request_id'])
        newreward=float(R.hget('m4:bandit:item:'+sample,'reward') or 0)
        expected=int(kind in ('cart','purchase','outfit_pick'))
        check(kind+'_features_reward_dedup',abs(newreward-oldreward-reward)<1e-8 and int(R.get('m4:user:'+USER+':feature_version'))==version+expected and duplicate['duplicate'] and record['request_id']!=after['request_id'])
        if expected:
            rec,_=recommendations();check(kind+'_cache_invalidated',not rec['cache_hit'])
        history.append({'event':kind,'reward_delta':newreward-oldreward,'feature_version_delta':expected})
    RESULT['event_changes']=history
    search,_=call('POST','/api/search',{'query':'검정 와이드 슬랙스 5만원 이하','top_k':30},label='search')
    personal,_=call('POST','/api/personalized-search',{'user_id':USER,'query':'검정 와이드 슬랙스 5만원 이하','top_k':30},label='personalized_search')
    original={r['item_id'] for r in personal['similarity_results']};personal_ids={r['item_id'] for r in personal['personalized_results']}
    check('personalized_candidate_price_preservation',bool(personal_ids) and personal_ids<=original and all(r['price']<=50000 for r in personal['personalized_results']))
    check('search_keyword_ai_off',search['search_mode']=='keyword' and search['ai']['provider_calls']==0)
    check('wide_residual',search['parsed_query']['fit'] is None and '와이드' in search['parsed_query']['residual'])
    call('GET','/api/items/'+sample,label='item')
    for size in ('thumb','original'):call('GET',f'/api/images/{sample}?size={size}',label='image_'+size)
    call('POST','/api/explain-results',{'user_id':USER,'item_ids':[sample],'context':'검수'},label='explain')
    image=io.BytesIO();Image.new('RGB',(240,240),'blue').save(image,'PNG');encoded=base64.b64encode(image.getvalue()).decode()
    uploaded,_=call('POST','/api/search',{'query':'셔츠','image_base64':encoded},label='upload_text')
    check('upload_id_returned',bool(uploaded['upload_id']))
    call('POST','/api/search',{'image_base64':encoded},503,label='image_only_off')
    call('POST','/api/search',{'image_base64':base64.b64encode(b'broken').decode()},422,label='invalid_upload')
    gif=io.BytesIO();Image.new('RGB',(10,10)).save(gif,'GIF')
    call('POST','/api/search',{'image_base64':base64.b64encode(gif.getvalue()).decode()},422,label='gif_upload')
    jpg=io.BytesIO();Image.new('RGB',(240,240),'blue').save(jpg,'JPEG')
    call('POST','/api/search',{'query':'셔츠','image_base64':base64.b64encode(jpg.getvalue()[:-20]).decode()},422,label='truncated_jpeg')
    call('POST','/api/search',{'image_base64':base64.b64encode(b'x'*(5*1024*1024+1)).decode()},422,label='oversize_upload')
    for path in ('/api/items/missing','/api/images/missing','/missing'):
        call('GET',path,status=404,label=path)
    call('POST','/api/events',{'user_id':USER,'event_type':'unknown'},422,label='invalid_event')
    call('GET','/api/images/'+sample+'?size=bad',status=422,label='invalid_size')
    rejected=next(r['item_id'] for r in pq.read_table(ROOT/'data/index'/VERSION/'items.parquet',columns=['item_id','curation_status']).to_pylist() if r['curation_status']=='rejected')
    call('GET','/api/items/'+rejected,status=404,label='rejected_item')
    call('GET','/api/images/'+rejected,status=404,label='rejected_image')
    call('GET','/api/search',status=405,label='wrong_method')
    cors=CLIENT.options(BASE+'/api/search',headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':'POST'})
    check('cors_metadata',cors.status_code==200 and cors.json()['catalog_version']==VERSION and cors.headers['access-control-allow-origin']=='http://localhost:5173')
    features,_=call('GET','/api/features/'+USER,label='features')
    RESULT['ttls']={k:R.ttl('m4:user:'+USER+':'+k) for k in ('recent_clicks','click_count','session_interest','persona_scores','preferences')}
    check('feature_ttls',all(0<RESULT['ttls'][k]<=7*86400 for k in ('recent_clicks','click_count','session_interest')) and 0<RESULT['ttls']['persona_scores']<=30*86400)
    latency('ai_off_redis_normal_cache_miss',lambda i:recommendations(USER+'-miss-'+str(i)))
    latency('ai_off_redis_normal_cache_hit',lambda i:recommendations())
    latency('ai_off_search',lambda i:call('POST','/api/search',{'query':'검정 와이드 슬랙스','top_k':12}))
    latency('ai_off_personalized',lambda i:call('POST','/api/personalized-search',{'user_id':USER,'query':'검정 와이드 슬랙스','top_k':12}))
    return sample,encoded


def failures(sample,encoded):
    docker('stop','m4-audit-search')
    try:
        call('POST','/api/search',{'query':'슬랙스'},503,label='search_down')
        rec,_=recommendations(USER+'-searchdown');check('recommend_survives_search_outage',bool(rec['recommendations']))
    finally:docker('start','m4-audit-search');ready(BASE+'/health')
    docker('stop','m4-audit-rec')
    try:
        rec,_=recommendations(USER+'-recdown',target_audience='women');RESULT['responses']['rec_down']=rec
        check('rec_fallback_gender',rec['model_type']=='rule_fallback' and 'rec' in rec['degraded'] and all(r['gender'] in ('women','unisex') for r in rec['recommendations']))
        result,_=call('POST','/api/personalized-search',{'user_id':USER,'query':'슬랙스 5만원 이하','top_k':12},label='personal_rec_down')
        check('rec_outage_search_constraints',all(r['price']<=50000 for r in result['personalized_results']) and {r['item_id'] for r in result['personalized_results']}<={r['item_id'] for r in result['similarity_results']})
    finally:docker('start','m4-audit-rec');ready(BASE+'/health')
    docker('pause','m4-audit-redis')
    try:
        rec,elapsed=recommendations(USER);RESULT['responses']['redis_down_first']={'body':rec,'ms':elapsed}
        check('redis_fallback_default',rec['persona_source']=='default' and not rec['cache_hit'] and 'redis' in rec['degraded'])
        call('POST','/api/events',{'user_id':USER,'event_type':'click','item_id':sample},503,label='event_redis_down')
        call('POST','/api/onboarding/select',{'user_id':USER,'persona_scores':{'practical':100}},503,label='select_redis_down')
        call('POST','/api/onboarding',{'user_id':USER,'description':'차분한 분위기를 원해요'},label='onboarding_redis_down')
        latency('ai_off_redis_down',lambda i:recommendations(USER+'-down-'+str(i)))
        call('POST','/api/search',{'query':'슬랙스'},label='search_redis_down')
    finally:docker('unpause','m4-audit-redis');ready(BASE+'/health',seconds=40)
    launch('minio-fault','pickwear-api-gateway',['python','-m','uvicorn','api_gateway.app:app','--host','0.0.0.0','--port','8000'],
           '127.0.0.1:8005:8000',{'OBJECT_STORE_ENDPOINT':'http://127.0.0.1:1'})
    try:
        ready('http://127.0.0.1:8005/health',require_ok=False)
        call('GET','/api/images/'+sample,status=503,label='minio_down_image',base='http://127.0.0.1:8005')
        call('POST','/api/search',{'query':'셔츠','image_base64':encoded},503,label='minio_down_upload',base='http://127.0.0.1:8005')
    finally:docker('rm','-f','m4-audit-minio-fault')


if __name__=='__main__':
    try:
        sample,encoded=healthy();failures(sample,encoded)
        RESULT['ai_after']=counters();check('actual_provider_call_delta_zero',RESULT['ai_before']==RESULT['ai_after'])
        RESULT['ended_utc']=datetime.now(timezone.utc).isoformat();RESULT['passed']=all(RESULT['checks'].values());save()
        print(json.dumps({'passed':RESULT['passed'],'checks':len(RESULT['checks']),'ai_before':RESULT['ai_before'],'ai_after':RESULT['ai_after'],'latency':{k:{a:b for a,b in v.items() if a!='samples_ms'} for k,v in RESULT['latency'].items()}},ensure_ascii=False))
    finally:save();CLIENT.close()
