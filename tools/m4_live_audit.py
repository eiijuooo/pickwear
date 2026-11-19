"""Explicit, bounded live checks. No credentials emitted; never overwrites evidence."""
import base64,json,time,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx,redis
import m4_audit_env as env
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common.ai_gateway import public_configuration,configuration

DEST=ROOT/'evaluation/reports/m4_live_20261116'
PREFIX='m4-live-20261116:'
BASE='http://127.0.0.1:8006'
LIMIT=6
R=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)

def now():return datetime.now(timezone(timedelta(hours=9))).isoformat()
def save(name,value):(DEST/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def counts():return {p:int(R.get(PREFIX+'metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
def start():
    DEST.mkdir(exist_ok=True)
    if (DEST/'plan.json').exists():raise RuntimeError('existing_live_plan_do_not_repeat')
    config=public_configuration();assert config['key_status']=='present'
    save('plan.json',{'kst':now(),'config':config,'limit':LIMIT,'plan':['search text A3+A4 <=2','image-only A3 <=1','onboarding A4 <=1','explain A5 <=1','cache replay only after complete success; spare <=1'],
        'production_mode':'OFF until all core checks pass','no_sdk_retry':True,'shared_search_seconds':3,'isolated_daily_cap':LIMIT})
    env.docker('start','m4-audit-redis')
    original_limit=int(configuration().get('AI_DAILY_LIMIT',2000))
    assert sum(counts().values())==0,'do not reuse prior live ledger'
    env.PREFIX='m4-live-'
    extra={'AI_DISABLED':'0','AI_DAILY_LIMIT':str(min(LIMIT,original_limit)),'REDIS_KEY_PREFIX':PREFIX,
           'SEARCH_ENGINE_URL':'http://m4-live-search:8002','REC_MODELS_URL':'http://rec-models:8003'}
    ids={}
    ids['search']=env.launch('search','pickwear-search-engine',['python','-m','uvicorn','search_engine.app:app','--host','0.0.0.0','--port','8002'],extra=extra)
    ids['gateway']=env.launch('gateway','pickwear-api-gateway',['python','-m','uvicorn','api_gateway.app:app','--host','0.0.0.0','--port','8000'],'127.0.0.1:8006:8000',extra)
    health=env.ready(BASE+'/health')
    assert health['ai_configuration']['ai_disabled'] is False
    assert health['ai_configuration']['key_status']=='present'
    save('environment.json',{'kst':now(),'ids':ids,'health':health,'counters':counts()})
    print(json.dumps({'started':True,'config':health['ai_configuration'],'counters':counts()}))

def run():
    target=DEST/'requests.json'
    if target.exists():raise RuntimeError('existing_live_results_do_not_repeat')
    result={'started_kst':now(),'before':counts(),'requests':[]}
    save('requests.json',result)
    with httpx.Client(timeout=12,trust_env=False) as client:
        def call(label,path,payload,worst):
            before=counts()
            if sum(before.values())+worst>LIMIT:
                result['requests'].append({'label':label,'status':'not_executed_budget'});save('requests.json',result);return None
            start=time.perf_counter();response=client.post(BASE+path,json=payload)
            elapsed=(time.perf_counter()-start)*1000
            body=response.json();after=counts()
            entry={'label':label,'kst':now(),'http_status':response.status_code,'elapsed_ms':elapsed,'before':before,'after':after,
                   'delta':{p:after[p]-before[p] for p in before},'body':body}
            result['requests'].append(entry);save('requests.json',result)
            assert sum(after.values())<=LIMIT
            records=body.get('ai',{}).get('records',[])
            # Replays only if all AI operations succeeded; otherwise not a cache test.
            incomplete=any(t.get('stage')=='Q3' and t.get('note')=='ai_budget_exhausted' for t in body.get('trace',[]))
            if records and not incomplete and all(r['status'] in ('ok','cache') for r in records):
                start=time.perf_counter();response=client.post(BASE+path,json=payload)
                cached=response.json();end=counts()
                result['requests'].append({'label':label+'_cache','kst':now(),'http_status':response.status_code,
                    'elapsed_ms':(time.perf_counter()-start)*1000,'before':after,'after':end,'delta':{p:end[p]-after[p] for p in end},'body':cached})
                save('requests.json',result)
                assert end==after,'cache replay unexpectedly called provider; stop'
            return body
        # Read one existing object through production image API, no collection.
        items=client.get(BASE+'/api/personas').json()
        import pyarrow.parquet as pq
        version=(ROOT/'data/index/current').read_text().strip()
        item=next(r['item_id'] for r in pq.read_table(ROOT/'data/index'/version/'items.parquet',columns=['item_id','curation_status']).to_pylist() if r['curation_status'] in ('approved','flagged'))
        image=client.get('http://127.0.0.1:8000/api/images/'+item+'?size=original');image.raise_for_status()
        result['image']={'item_id':item,'bytes':len(image.content),'sha256':hashlib.sha256(image.content).hexdigest(),'source':'existing MinIO original via production GET'}
        call('text_search','/api/search',{'query':'차분하고 단정한 분위기의 셔츠','top_k':3},2)
        call('image_search','/api/search',{'image_base64':base64.b64encode(image.content).decode(),'top_k':3},1)
        call('onboarding','/api/onboarding',{'user_id':'m4-live-check','description':'차분하고 단정한 분위기를 원해요'},1)
        call('explain','/api/explain-results',{'user_id':'m4-live-check','item_ids':[item],'context':'이 상품의 색상과 형태를 간결하게 설명해 주세요'},1)
    result['after']=counts();result['ended_kst']=now();save('requests.json',result)
    print(json.dumps({'counters':result['after'],'requests':[{k:r[k] for k in ('label','http_status','delta') if k in r} for r in result['requests']]}))

if __name__=='__main__':
    {'start':start,'run':run}[sys.argv[1]]()
