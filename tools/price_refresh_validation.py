"""Isolated real-catalog price mechanism verification. Values are TEST ONLY."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import httpx
import pyarrow.parquet as pq
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.object_store import ObjectStore
from data_pipeline.price_contract import INPUT_SCHEMA,make_plan,digest
from data_pipeline.price_catalog import build,activate,rollback,SANDBOX_MARKER
from data_pipeline.state import write_json
from tools.price_refresh import template

OUT=ROOT/'tmp/v1-price-preview-20261124'
DATA=OUT/'data';NET='pw-price-20261124';BASE='v20261119-2200';NEXT='v20261124-2301'
ORIGIN='http://127.0.0.1:19780'
ROLES=('rec-models','search-engine','api-gateway','frontend')
CHANGES={'2383020':(39500,79000),'3792520':(120000,120000),'5186941':(20000,40000),'6066302':(19000,38000)}


def docker(*args):return subprocess.check_output(['docker',*args],text=True,encoding='utf-8',stderr=subprocess.STDOUT).strip()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(name,x):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,default=str)


def prepare():
    OUT.mkdir(exist_ok=True);(DATA/'index').mkdir(parents=True,exist_ok=False)
    shutil.copytree(ROOT/f'data/index/{BASE}',DATA/'index'/BASE)
    (DATA/'processed').mkdir();(DATA/'index/current').write_text(BASE+'\n')
    (DATA/SANDBOX_MARKER).write_text('ISOLATED TEST PRICES; NEVER TRANSFER TO PRODUCTION')
    for n in ('items.parquet','item_persona_scores.parquet'):shutil.copy2(DATA/'index'/BASE/n,DATA/'processed'/n)
    q=read(ROOT/'tmp/v1-candidate-validation-20261124/quality-fixed/quality.json')
    m=read(ROOT/'tmp/v1-candidate-validation-20261124/quality-fixed/matched-outfit/response.json')
    ids=set(CHANGES)
    ids.update(r['item_id'] for r in q['cases'][3]['response']['body']['similarity_results'])
    ids.update(r['item_id'] for rows in m['board']['body']['sets'] for r in rows)
    ids.update(r['item_id'] for r in m['warm']['body']['alternatives'])
    template(ROOT/'data',sorted(ids),OUT/'manual-price-input.pending.json')
    proof=OUT/'test-evidence.txt';proof.write_text('TEST ONLY. Synthetic changed prices exercise consistency; not retailer observations.')
    items={r['item_id']:r for r in pq.read_table(DATA/'index'/BASE/'items.parquet').to_pylist()}
    rows=[{'item_id':k,'status':'verified','price':p,'list_price':l,'discount_rate':1-p/l,
           'checked_at':'2026-11-24','source_url':items[k]['product_url'],
           'evidence_file':proof.name,'evidence_sha256':digest(proof)} for k,(p,l) in CHANGES.items()]
    rows.append({'item_id':'5514367','status':'failed','reason':'isolated_source_unavailable'})
    write_json(OUT/'test-observations.json',{'schema':INPUT_SCHEMA,'base_version':BASE,'test_only':True,'observations':rows})
    plan=make_plan(DATA/'index'/BASE,OUT/'test-observations.json',list(items.values()))
    write_json(OUT/'test-plan.json',plan)
    build(DATA,NEXT,OUT/'test-plan.json',OUT/'test-observations.json')
    save('prepared.json',{'scope':'TEST ONLY price changes; manual input template remains pending',
        'target_ids':sorted(ids),'changes':CHANGES,'candidate':NEXT,'base':BASE,'plan_sha':digest(OUT/'test-plan.json')})
    print('prepared isolated price candidate and manual target template',flush=True)


def start():
    docker('network','create','--internal',NET)
    private={'OBJECT_STORE_ACCESS_KEY':'price-'+secrets.token_hex(6),'OBJECT_STORE_SECRET_KEY':secrets.token_urlsafe(24),
        'SITE_PASSWORD':secrets.token_urlsafe(24),'ADMIN_TOKEN':secrets.token_urlsafe(24)}
    (OUT/'private.env').write_text('\n'.join(f'{k}={v}' for k,v in private.items())+'\n')
    mi=OUT/'minio.env';mi.write_text(f'MINIO_ROOT_USER={private["OBJECT_STORE_ACCESS_KEY"]}\nMINIO_ROOT_PASSWORD={private["OBJECT_STORE_SECRET_KEY"]}\n')
    roles={}
    for role,image,args in [('redis','redis:7.4-alpine',['redis-server','--appendonly','yes']),
        ('minio',docker('image','inspect','pickwear-v1-recovery-minio:20261119','--format','{{.Id}}'),['server','/data','--quiet'])]:
        name=NET+'-'+role;docker('volume','create',name)
        cmd=['run','-d','--name',name,'--network',NET,'--network-alias',role,'--memory','384m',
             '--mount',f'type=volume,source={name},target=/data']
        if role=='minio':cmd+=['--env-file',str(mi),'--entrypoint','minio','-p','127.0.0.1:19710:9000']
        roles[role]={'name':name,'id':docker(*cmd,image,*args)}
        if role=='minio':docker('network','connect','bridge',name)
    config={**private,'OBJECT_STORE_ENDPOINT':'http://127.0.0.1:19710','OBJECT_STORE_BUCKET':'price-review'}
    (OUT/'store.env').write_text('\n'.join(f'{k}={v}' for k,v in config.items())+'\n')
    store=ObjectStore(config)
    for _ in range(40):
        try:store.ensure_bucket();break
        except Exception:time.sleep(.25)
    source=ObjectStore();ids=read(OUT/'prepared.json')['target_ids']
    assets={r['item_id']:r for r in pq.read_table(ROOT/f'data/index/{BASE}/assets.snapshot.parquet').to_pylist()}
    for key in ids:
        for name in ('object_key','thumb_key'):
            obj=assets[key][name];body=source.get(obj)
            store.put(obj,body,'image/webp' if name=='thumb_key' else assets[key]['content_type'])
    env={**private,'APP_NAME':dotenv_values(ROOT/'.env')['APP_NAME'],'AI_DISABLED':'1',
        'AI_RUN_ID':'price-validation-no-provider','AI_RUN_EMBEDDING_LIMIT':'0','AI_RUN_GENERATION_LIMIT':'0','AI_DAILY_LIMIT':'0',
        'REDIS_URL':'redis://redis:6379/0','REDIS_KEY_PREFIX':'price-validation:','DATA_DIR':'/data',
        'SEARCH_ENGINE_URL':'http://search-engine:8002','REC_MODELS_URL':'http://rec-models:8003',
        'OBJECT_STORE_ENDPOINT':'http://minio:9000','OBJECT_STORE_BUCKET':'price-review','CT_RUN_EVAL':'0',
        'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
    envfile=OUT/'runtime.env';envfile.write_text('\n'.join(f'{k}={v}' for k,v in env.items())+'\n')
    images=read(ROOT/'tmp/v1-candidate-validation-20261124/images-fixed.json')['roles']
    for role in ROLES:
        name=NET+'-'+role;port={'rec-models':8003,'search-engine':8002,'api-gateway':8000,'frontend':3000}[role]
        args=['run','-d','--name',name,'--network',NET,'--network-alias',role,'--env-file',str(envfile),
            '--memory','1536m' if role!='frontend' else '192m','--cpus','2','-e',f'APP_ROLE={role}','-e',f'PORT={port}',
            '-e','GATEWAY_HOST=api-gateway','-e','GATEWAY_PORT=8000']
        if role=='frontend':args+=['-p','127.0.0.1:19780:3000']
        else:args+=['--mount',f'type=bind,source={DATA},target=/data,readonly']
        roles[role]={'name':name,'id':docker(*args,images[role]['id']),'image':images[role]['id']}
        if role=='frontend':docker('network','connect','bridge',name)
        wait(role,port)
    save('stack.json',roles);print('isolated actual role images ready',flush=True)


def wait(role,port):
    for _ in range(90):
        if role=='frontend':
            try:
                if httpx.get(ORIGIN+'/readyz',trust_env=False,timeout=2).status_code==200:return
            except httpx.HTTPError:pass
        else:
            r=subprocess.run(['docker','exec',NET+'-'+role,'python','-c',f"import urllib.request;assert urllib.request.urlopen('http://127.0.0.1:{port}/health',timeout=2).status==200"],capture_output=True)
            if not r.returncode:return
        time.sleep(.5)
    raise RuntimeError(role+' not ready')


def restart():
    for role,port in [('rec-models',8003),('search-engine',8002),('api-gateway',8000)]:
        docker('restart',NET+'-'+role);wait(role,port)


def sample(phase):
    private=dotenv_values(OUT/'private.env');result={'phase':phase,'requests':{}}
    with httpx.Client(base_url=ORIGIN,auth=('viewer',private['SITE_PASSWORD']),trust_env=False,timeout=10) as c:
        def call(key,path,payload=None):
            start=time.perf_counter();r=c.post(path,json=payload) if payload is not None else c.get(path)
            body=r.json();result['requests'][key]={'status':r.status_code,'ms':(time.perf_counter()-start)*1000,'body':body,'input':payload}
            assert r.status_code==200,(key,r.status_code);return body
        user='price-validation-user'
        call('save','/api/onboarding/select',{'user_id':user,'persona_scores':{'value':100.0}})
        call('search','/api/personalized-search',{'user_id':user,'query':'유니폼브릿지 바지 5만원 이하','top_k':50,'target_audience':'men'})
        call('recommend',f'/api/recommend?user_id={user}&top_n=50&target_audience=men')
        board=call('board','/api/budget-set',{'user_id':user,'budget':200000,'anchor_item_id':'2383020','target_audience':'men'})
        rows=board['sets'][0]
        call('swap','/api/outfit/swap',{'user_id':user,'budget':200000,'target_audience':'men',
            'item_ids':[r['item_id'] for r in rows],'swap_slot':'top'})
        # Same exact old set exercises changed slot price and remaining-price totals.
        call('fixed-set-swap','/api/outfit/swap',{'user_id':user+'-fixed','budget':200000,'target_audience':'men',
            'item_ids':['5186941','2383020','7397184'],'swap_slot':'top'})
    current=(DATA/'index/current').read_text().strip();catalog={r['item_id']:r for r in pq.read_table(DATA/'index'/current/'items.parquet').to_pylist()}
    for rows in result['requests']['board']['body']['sets']:
        assert all(r['price']==catalog[r['item_id']]['price'] for r in rows)
        assert sum(r['price'] for r in rows)==rows[0]['set_total_price']<=200000
        assert any(r['item_id']=='2383020' and r['locked'] for r in rows)
    for name in ('swap','fixed-set-swap'):
        kept=[i for i in result['requests'][name]['input']['item_ids'] if catalog[i]['slot']!='top']
        oldtop=next(i for i in result['requests'][name]['input']['item_ids'] if catalog[i]['slot']=='top')
        for r in result['requests'][name]['body']['alternatives']:
            assert r['price']==catalog[r['item_id']]['price']
            assert r['set_total_price']==sum(catalog[i]['price'] for i in kept)+r['price']
            assert r['delta_price']==r['price']-catalog[oldtop]['price']
    assert all(r['price']<=50000 for r in result['requests']['search']['body']['results'])
    result['checks']={'catalog_version':current,'card_prices_and_outfit_totals':True,'swap_total_and_delta':True,'price_filter':True}
    result['changed_items']={k:{f:catalog[k][f] for f in ('price','list_price','discount_rate','price_checked_at')} for k in CHANGES}
    result['failed_item']=catalog['5514367']
    save(phase+'.json',result);print(phase,'passed real HTTP consistency',flush=True)


def transition(action):
    store=ObjectStore(dotenv_values(OUT/'store.env'))
    r=activate(DATA,NEXT,digest(OUT/'test-plan.json'),BASE,store) if action=='activate' else rollback(DATA,NEXT,store)
    save(action+'.json',r);restart()


def compare():
    from rec_models.ranking_service import minmax
    observations={p:read(OUT/(p+'.json')) for p in ('before','after','restored')}
    checks={};details={}
    for phase,doc in observations.items():
        version=doc['checks']['catalog_version']
        items={r['item_id']:r for r in pq.read_table(DATA/'index'/version/'items.parquet').to_pylist()}
        scores={r['item_id']:r for r in pq.read_table(DATA/'index'/version/'item_persona_scores.parquet').to_pylist()}
        rows=doc['requests']['search']['body']['results']
        norms=dict(zip([r['item_id'] for r in rows],minmax([scores[r['item_id']]['value'] for r in rows])))
        personal=doc['requests']['search']['body']['personalized_results']
        checks[phase+'_personalization_reads_matching_catalog']=all(abs(r['personal_components']['persona_norm']-norms[r['item_id']])<1e-9 for r in personal)
        rec=doc['requests']['recommend']['body']['recommendations']
        checks[phase+'_recommendation_prices_and_fit']=all(r['price']==items[r['item_id']]['price'] and abs(r['persona_fit']-scores[r['item_id']]['value'])<1e-9 for r in rec)
        checks[phase+'_zero_provider_attempts']=all(not r['body'].get('ai',{}).get('provider_calls',0) for r in doc['requests'].values())
        details[phase]={'anchor_in_50k_results':any(r['item_id']=='2383020' for r in rows),
            'price_fields':doc['changed_items'],'personalization_rows':len(personal),'recommendation_rows':len(rec)}
    before,after,restored=[observations[p] for p in ('before','after','restored')]
    checks['price_fields_restored']=before['changed_items']==restored['changed_items']
    checks['failed_price_and_date_preserved']=before['failed_item']==after['failed_item']==restored['failed_item']
    checks['price_filter_changes_and_restores']=[details[p]['anchor_in_50k_results'] for p in observations]==[False,True,False]
    checks['processed_bytes_restored']=all(digest(DATA/'processed'/n)==digest(DATA/'index'/BASE/n) for n in ('items.parquet','item_persona_scores.parquet'))
    assert all(checks.values()),checks
    save('comparison.json',{'scope':'TEST ONLY; no live retailer observations','checks':checks,'details':details})
    print('saved HTTP/catalog comparison passed',len(checks),'checks',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','start','before','activate','after','rollback','restored','compare','stop']);a=p.parse_args()
    if a.action=='prepare':prepare()
    elif a.action=='start':start()
    elif a.action in ('activate','rollback'):transition(a.action)
    elif a.action=='compare':compare()
    elif a.action=='stop':
        for r in reversed(list(read(OUT/'stack.json').values())):docker('stop',r['id'])
    else:sample(a.action)
