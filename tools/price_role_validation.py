"""Real verified prices in separate /state roots; isolated HTTP, no providers."""
import argparse,json,shutil,subprocess,sys,time,secrets
from pathlib import Path
import httpx
import pyarrow.parquet as pq
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.object_store import ObjectStore
from data_pipeline.price_contract import digest
from data_pipeline.price_catalog import activate,rollback
from tools.price_catalog_handoff import stage,sync_job_base

OUT=ROOT/'tmp/v1-price-review-20261125'
DATA=OUT/'candidate-data';BASE='v20261119-2200';NEXT='v20261125-0215'
NET='pw-real-price-20261125';ORIGIN='http://127.0.0.1:19880'
ROLES=('rec-models','search-engine','api-gateway')
PORTS={'rec-models':8003,'search-engine':8002,'api-gateway':8000,'frontend':3000}

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,default=str)
def docker(*args):return subprocess.check_output(['docker',*args],text=True,encoding='utf-8',stderr=subprocess.STDOUT).strip()
def root(role):return OUT/'states'/role

def prepare():
    results={}
    for role in (*ROLES,'price-job'):
        data=root(role);(data/'index').mkdir(parents=True,exist_ok=False)
        shutil.copytree(DATA/'index'/BASE,data/'index'/BASE)
        (data/'processed').mkdir();(data/'index/current').write_text(BASE+'\n')
        for n in ('items.parquet','item_persona_scores.parquet'):shutil.copy2(data/'index'/BASE/n,data/'processed'/n)
        results[role]=stage(DATA,data,NEXT,digest(OUT/'reviewed-plan.json'),BASE)
    assert all(r['files']==results['rec-models']['files'] for r in results.values())
    save('role-staging.json',results)

def wait(role):
    for _ in range(50):
        try:
            if role=='frontend':
                if httpx.get(ORIGIN+'/readyz',trust_env=False,timeout=2).status_code==200:return
            else:
                code=f"import urllib.request;assert urllib.request.urlopen('http://127.0.0.1:{PORTS[role]}/health',timeout=2).status==200"
                if not subprocess.run(['docker','exec',NET+'-'+role,'python','-c',code],capture_output=True).returncode:return
        except httpx.HTTPError:pass
        time.sleep(.5)
    raise RuntimeError(role+' not ready')

def start():
    docker('network','create','--internal',NET)
    private={k:secrets.token_urlsafe(24) for k in ('OBJECT_STORE_ACCESS_KEY','OBJECT_STORE_SECRET_KEY','SITE_PASSWORD','ADMIN_TOKEN')}
    (OUT/'private.env').write_text('\n'.join(f'{k}={v}' for k,v in private.items())+'\n')
    (OUT/'minio.env').write_text(f'MINIO_ROOT_USER={private["OBJECT_STORE_ACCESS_KEY"]}\nMINIO_ROOT_PASSWORD={private["OBJECT_STORE_SECRET_KEY"]}\n')
    stack={}
    for role,image,args in [('redis','redis:7.4-alpine',['redis-server','--appendonly','yes']),
        ('minio',docker('image','inspect','pickwear-v1-recovery-minio:20261119','--format','{{.Id}}'),['server','/data','--quiet'])]:
        name=NET+'-'+role;docker('volume','create',name)
        cmd=['run','-d','--name',name,'--network',NET,'--network-alias',role,'--memory','384m',
             '--mount',f'type=volume,source={name},target=/data']
        if role=='minio':cmd+=['--env-file',str(OUT/'minio.env'),'--entrypoint','minio','-p','127.0.0.1:19810:9000']
        stack[role]={'name':name,'id':docker(*cmd,image,*args)}
        if role=='minio':docker('network','connect','bridge',name)
    store_config={**private,'OBJECT_STORE_ENDPOINT':'http://127.0.0.1:19810','OBJECT_STORE_BUCKET':'verified-price-review'}
    (OUT/'store.env').write_text('\n'.join(f'{k}={v}' for k,v in store_config.items())+'\n')
    store=ObjectStore(store_config)
    for _ in range(40):
        try:store.ensure_bucket();break
        except Exception:time.sleep(.25)
    source=ObjectStore();ids={r['item_id'] for r in read(OUT/'input/observations.json')['observations']}
    assets={r['item_id']:r for r in pq.read_table(DATA/'index'/BASE/'assets.snapshot.parquet').to_pylist()}
    for key in ids:
        for n in ('object_key','thumb_key'):
            obj=assets[key][n];store.put(obj,source.get(obj),'image/webp' if n=='thumb_key' else assets[key]['content_type'])
    env={**private,'APP_NAME':dotenv_values(ROOT/'.env')['APP_NAME'],'AI_DISABLED':'1',
        'AI_RUN_ID':'verified-price-review-no-provider','AI_RUN_EMBEDDING_LIMIT':'0','AI_RUN_GENERATION_LIMIT':'0',
        'AI_DAILY_LIMIT':'0','REDIS_URL':'redis://redis:6379/0','REDIS_KEY_PREFIX':'price-review:',
        'DATA_DIR':'/state','SEARCH_ENGINE_URL':'http://search-engine:8002','REC_MODELS_URL':'http://rec-models:8003',
        'OBJECT_STORE_ENDPOINT':'http://minio:9000','OBJECT_STORE_BUCKET':'verified-price-review','CT_RUN_EVAL':'0',
        'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
    envfile=OUT/'runtime.env';envfile.write_text('\n'.join(f'{k}={v}' for k,v in env.items())+'\n')
    images=read(ROOT/'tmp/v1-candidate-validation-20261124/images-fixed.json')['roles']
    for role in (*ROLES,'frontend'):
        name=NET+'-'+role
        cmd=['run','-d','--name',name,'--network',NET,'--network-alias',role,'--env-file',str(envfile),
             '--memory',{'api-gateway':'1100m','rec-models':'800m','search-engine':'750m','frontend':'128m'}[role],
             '--cpus','2','-e',f'APP_ROLE={role}','-e',f'PORT={PORTS[role]}','-e','GATEWAY_HOST=api-gateway','-e','GATEWAY_PORT=8000']
        if role=='frontend':cmd+=['-p','127.0.0.1:19880:3000']
        else:cmd+=['--mount',f'type=bind,source={root(role)},target=/state,readonly']
        stack[role]={'name':name,'id':docker(*cmd,images[role]['id']),'image':images[role]['id']}
        if role=='frontend':docker('network','connect','bridge',name)
        wait(role)
    save('stack.json',stack)

def client():
    return httpx.Client(base_url=ORIGIN,auth=('viewer',dotenv_values(OUT/'private.env')['SITE_PASSWORD']),trust_env=False,timeout=12)

def versions():
    values={}
    for role in ROLES:
        code=f"import json,urllib.request;d=json.load(urllib.request.urlopen('http://127.0.0.1:{PORTS[role]}/health'));print(json.dumps({{k:d.get(k) for k in ('catalog_version','status','degraded')}}))"
        values[role]=json.loads(docker('exec',NET+'-'+role,'python','-c',code))
    with client() as c:
        r=c.post('/api/personalized-search',json={'user_id':'price-transition','query':'바지','top_k':12})
        values['customer_search']={'status':r.status_code,'body':r.json()}
    return values

def transition(action,label):
    result={'action':action,'roles':{}};store=ObjectStore(dotenv_values(OUT/'store.env'))
    for role in (ROLES if action=='activate' else tuple(reversed(ROLES))):
        value=activate(root(role),NEXT,digest(OUT/'reviewed-plan.json'),BASE,store) if action=='activate' else rollback(root(role),NEXT,store)
        docker('restart',NET+'-'+role);wait(role)
        result['roles'][role]={'pointer':value,'observed':versions()}
    current=NEXT if action=='activate' else BASE
    hashes={r:digest(root(r)/'index'/current/'manifest.json') for r in ROLES}
    assert len(set(hashes.values()))==1
    result['matching_loaded_manifest']=hashes
    save(label+'.json',result)

def sample(label):
    version=(root('api-gateway')/'index/current').read_text().strip()
    result={'catalog_version':version,'requests':{},'checks':{}}
    with client() as c:
        def call(name,path,payload=None):
            t=time.perf_counter();r=c.post(path,json=payload) if payload is not None else c.get(path)
            result['requests'][name]={'status':r.status_code,'ms':(time.perf_counter()-t)*1000,'input':payload,'body':r.json()}
            if r.status_code!=200:save(label+'-failed.json',result)
            assert r.status_code==200,(name,r.status_code);return r.json()
        user='verified-price-review'
        call('save','/api/onboarding/select',{'user_id':user,'persona_scores':{'value':100.0}})
        call('filter','/api/personalized-search',{'user_id':user,'query':'유니폼브릿지 바지 6만원 이하','top_k':50,'target_audience':'men'})
        call('shirt','/api/personalized-search',{'user_id':user,'query':'릴렉스드 16W 코듀로이 셔츠 브라운','top_k':50})
        call('recommend',f'/api/recommend?user_id={user}&top_n=50&target_audience=men')
        board=call('board','/api/budget-set',{'user_id':user,'budget':200000,'anchor_item_id':'2383020','target_audience':'men'})
        call('swap','/api/outfit/swap',{'user_id':user,'budget':200000,'target_audience':'men',
            'item_ids':['5186941','2383020','7397184'],'swap_slot':'top'})
    items={r['item_id']:r for r in pq.read_table(root('api-gateway')/'index'/version/'items.parquet').to_pylist()}
    scores={r['item_id']:r for r in pq.read_table(root('api-gateway')/'index'/version/'item_persona_scores.parquet').to_pylist()}
    for rows in board['sets']:
        assert all(r['price']==items[r['item_id']]['price'] for r in rows)
        assert sum(r['price'] for r in rows)==rows[0]['set_total_price']<=200000
        assert any(r['item_id']=='2383020' and r['locked'] for r in rows)
    for r in result['requests']['swap']['body']['alternatives']:
        assert r['price']==items[r['item_id']]['price']
        assert r['set_total_price']==items['2383020']['price']+items['7397184']['price']+r['price']
        assert r['delta_price']==r['price']-items['5186941']['price']
    for r in result['requests']['recommend']['body']['recommendations']:
        assert r['price']==items[r['item_id']]['price']
        assert abs(r['persona_fit']-scores[r['item_id']]['value'])<1e-9
    filtered=result['requests']['filter']['body']['results'];assert all(r['price']<=60000 for r in filtered)
    result['checks']={'prices_totals_swap_deltas':True,'recommend_price_and_fit':True,'filter_max_60000':True,
        'wide_pants_in_filter':any(r['item_id']=='2383006' for r in filtered),
        'no_provider_attempts':all(not r['body'].get('ai',{}).get('provider_calls',0) for r in result['requests'].values())}
    assert result['checks']['no_provider_attempts']
    save(label+'.json',result);print(json.dumps(result['checks']))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','start','sample','activate','rollback','sync-job','stop'])
    p.add_argument('--label');a=p.parse_args()
    if a.action=='prepare':prepare()
    elif a.action=='start':start()
    elif a.action in ('activate','rollback'):transition(a.action,a.label or a.action)
    elif a.action=='sample':sample(a.label)
    elif a.action=='sync-job':
        h=digest(root('api-gateway')/'index'/NEXT/'manifest.json')
        save('job-base-sync.json',sync_job_base(root('api-gateway'),root('price-job'),NEXT,h,BASE))
    else:
        guarded=OUT/'frontend-guard-image.json'
        if guarded.exists():docker('stop',read(guarded)['container'])
        for row in reversed(list(read(OUT/'stack.json').values())):docker('stop',row['id'])
