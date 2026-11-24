"""Role-image comparison, isolated volumes/network, no production mutation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/v1-candidate-validation-20261124'
NETWORK='pw-candidate-20261124'
ROLES=('rec-models','search-engine','api-gateway','ct-pipeline','frontend')
PORTS={'api-gateway':19500,'search-engine':19502,'rec-models':19503,'frontend':19580}
BASELINE='5498e378e5a3c517523258e5855fab54bc1c4064'
sys.path.insert(0,str(ROOT))


def run(*args):
    return subprocess.check_output(list(args),cwd=ROOT,text=True,encoding='utf-8',stderr=subprocess.STDOUT).strip()


def docker(*args):return run('docker',*args)


def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def build(label):
    source=ROOT
    if label=='baseline':
        source=OUT/'baseline-source';source.mkdir(exist_ok=False)
        archive=OUT/'baseline-source.tar'
        run('git','archive','--format=tar','--output='+str(archive),BASELINE)
        with tarfile.open(archive) as f:f.extractall(source,filter='data')
    sha=BASELINE if label=='baseline' else run('git','rev-parse','HEAD')
    images={}
    for role in ROLES:
        tag=f'pw-candidate:{label}-{role}'
        file='infra/railway/frontend.Dockerfile' if role=='frontend' else 'infra/railway/backend.Dockerfile'
        log=OUT/f'build-{label}-{role}.log'
        with log.open('x',encoding='utf-8') as f:
            subprocess.run(['docker','build','--label',f'pickwear.role={role}','--label',f'pickwear.source={sha}',
                '-t',tag,'-f',str(source/file),str(source)],stdout=f,stderr=subprocess.STDOUT,check=True)
        images[role]={'tag':tag,'id':docker('image','inspect',tag,'--format','{{.Id}}'),'dockerfile':file}
        print(label,role,'built',flush=True)
    source_files={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest()
        for name in ('common','api_gateway','search_engine','rec_models','ct_pipeline','frontend/src')
        for p in (source/name).rglob('*') if p.is_file() and p.suffix in ('.py','.ts','.tsx','.css')}
    save(f'images-{label}.json',{'source_sha':sha,'source_sha_meaning':'base checkout; verify source_files for uncommitted changes',
        'source_files':source_files,'roles':images})


def infra():
    import redis
    OUT.mkdir(exist_ok=True)
    from dotenv import dotenv_values
    if not (OUT/'private.env').exists():
        docker('network','create','--internal',NETWORK)
        env={'OBJECT_STORE_ACCESS_KEY':'isolated-'+secrets.token_hex(6),'OBJECT_STORE_SECRET_KEY':secrets.token_urlsafe(24),
             'SITE_PASSWORD':secrets.token_urlsafe(20),'ADMIN_TOKEN':secrets.token_urlsafe(24)}
        (OUT/'private.env').write_text('\n'.join(f'{k}={v}' for k,v in env.items())+'\n',encoding='utf-8')
    else:env=dotenv_values(OUT/'private.env')
    mi=OUT/'minio.env';mi.write_text(f'MINIO_ROOT_USER={env["OBJECT_STORE_ACCESS_KEY"]}\nMINIO_ROOT_PASSWORD={env["OBJECT_STORE_SECRET_KEY"]}\n',encoding='utf-8')
    rec={}
    for role,port,image,args in [('redis',16390,'redis:7.4-alpine',['redis-server','--appendonly','yes']),
        ('minio',19010,docker('image','inspect','pickwear-v1-recovery-minio:20261119','--format','{{.Id}}'),['server','/data','--quiet'])]:
        name=f'{NETWORK}-{role}';volume=name
        docker('volume','create',volume)
        cmd=['run','-d','--name',name,'--network',NETWORK,'--network-alias',role,
             '--memory','384m','--cpus','1','-p',f'127.0.0.1:{port}:'+('6379' if role=='redis' else '9000'),
             '--mount',f'type=volume,source={volume},target=/data']
        if role=='minio':cmd+=['--env-file',str(mi),'--entrypoint','minio']
        existing=docker('ps','-aq','--filter','name=^/'+name+'$')
        identifier=docker('inspect',name,'--format','{{.Id}}') if existing else docker(*cmd,image,*args)
        networks=json.loads(docker('inspect',name,'--format','{{json .NetworkSettings.Networks}}'))
        if 'bridge' not in networks:docker('network','connect','bridge',name)
        rec[role]={'name':name,'id':identifier,'image':image,'volume':volume}
    save('infra.json',rec)
    r=redis.Redis(host='127.0.0.1',port=16390)
    for _ in range(40):
        try:
            if r.ping():break
        except redis.RedisError:time.sleep(.25)
    save('redis-version.json',{'version':r.info()['redis_version']})
    seed_assets()


def seed_assets(ids=None):
    import pyarrow.parquet as pq
    from dotenv import dotenv_values
    from common.object_store import ObjectStore
    cfg=dotenv_values(OUT/'private.env')
    target=ObjectStore({'OBJECT_STORE_ENDPOINT':'http://127.0.0.1:19010','OBJECT_STORE_BUCKET':'review',**cfg})
    target.ensure_bucket();source=ObjectStore()
    version=(ROOT/'data/index/current').read_text().strip()
    wanted=set(ids or (p.stem for p in (ROOT/'tmp/v1-search-guidance-20261124/assets').glob('*.image')))
    rows=[r for r in pq.read_table(ROOT/f'data/index/{version}/assets.snapshot.parquet').to_pylist() if r['item_id'] in wanted]
    def copy(row):
        result=[]
        for field in ('object_key','thumb_key'):
            key=row[field]
            if target.head(key) is None:
                body=source.get(key);target.put(key,body,'image/webp' if field=='thumb_key' else row.get('content_type','image/jpeg'))
                result.append({'key':key,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()})
        return result
    with ThreadPoolExecutor(max_workers=3) as pool:copied=[x for group in pool.map(copy,rows) for x in group]
    save(f'assets-{time.time_ns()}.json',{'source':'local existing object store, read only','items':len(rows),'copied':copied})
    print('isolated asset samples',len(rows),flush=True)


def seed_cache(prefix):
    import redis
    from common.ai_gateway import INPUT_PROTOCOL,DIMENSION,EMBEDDING_MODEL,image_input,PROMPTS
    client=redis.Redis(host='127.0.0.1',port=16390)
    vectors=json.loads((ROOT/'tmp/railway-20261123/demo-final/cached-inputs.json').read_text(encoding='utf-8'))['vectors']
    text=(PROMPTS/'embedding_text.txt').read_text(encoding='utf-8').strip()+' 카키 바지 주말 산책'
    photo=image_input((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes())
    for kind,payload,name in [('embed_text',text.encode(),'text_embedding'),('embed_image',photo,'photo_embedding')]:
        contract=json.dumps([EMBEDDING_MODEL,DIMENSION,INPUT_PROTOCOL,kind,hashlib.sha256(payload).hexdigest(),None],sort_keys=True)
        key=prefix+'cache:query_embedding:'+hashlib.sha256(contract.encode()).hexdigest()
        client.set(key,json.dumps(vectors[name]),ex=86400)


def start(label,mode):
    import httpx
    from dotenv import dotenv_values
    images=json.loads((OUT/f'images-{label}.json').read_text(encoding='utf-8'))
    private=dotenv_values(OUT/'private.env');prefix=f'{label}-{mode}:'
    env={**private,'APP_NAME':'Pickwear','AI_DISABLED':'1' if mode=='perf' else '0',
        'LLM_API_KEY':'isolated-cache-only-never-real','LLM_PROVIDER':'gemini',
        'AI_RUN_ID':'no-provider','AI_RUN_EMBEDDING_LIMIT':'0','AI_RUN_GENERATION_LIMIT':'0','AI_DAILY_LIMIT':'0',
        'GENERATION_MODEL':'gemini-3.1-flash-lite','GENERATION_THINKING_LEVEL':'MINIMAL','QUERY_EMBEDDING_MODEL':'gemini-embedding-2','EMBEDDING_DIM':'768',
        'REDIS_URL':'redis://redis:6379/0','REDIS_KEY_PREFIX':prefix,'DATA_DIR':'/data',
        'SEARCH_ENGINE_URL':'http://search-engine:8002','REC_MODELS_URL':'http://rec-models:8003',
        'OBJECT_STORE_ENDPOINT':'http://minio:9000','OBJECT_STORE_BUCKET':'review','CT_RUN_EVAL':'0',
        'ATTR_MODE_CATEGORY':'filter','ATTR_MODE_SUB_CATEGORY':'filter','ATTR_MODE_GENDER':'filter',
        'ATTR_MODE_COLOR_MAIN':'soft','ATTR_MODE_FIT':'soft','ATTR_MODE_SEASON':'soft',
        'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','PYTHONPATH':'/review:/app','PW_PROBE':'1'}
    envfile=OUT/f'{label}-{mode}.env';envfile.write_text('\n'.join(f'{k}={v}' for k,v in env.items())+'\n',encoding='utf-8')
    seed_cache(prefix)
    started={}
    for role in ROLES:
        if role=='ct-pipeline':continue
        name=f'{NETWORK}-{label}-{mode}-{role}'
        port={'api-gateway':8000,'search-engine':8002,'rec-models':8003,'frontend':3000}[role]
        args=['run','-d','--name',name,'--network',NETWORK,'--network-alias',role,'--memory','1536m' if role!='frontend' else '192m','--cpus','2',
              '--env-file',str(envfile),'-e',f'APP_ROLE={role}','-e',f'PORT={port}','-e','GATEWAY_HOST=api-gateway','-e','GATEWAY_PORT=8000',
              '-p',f'127.0.0.1:{PORTS[role]}:{port}']
        if role!='frontend':
            for source,target in [(ROOT/'data/index','/data/index'),(ROOT/'data/processed','/data/processed'),(OUT/'probe','/review')]:
                args+=['--mount',f'type=bind,source={source},target={target},readonly']
        if role=='rec-models':args+=['-e','AI_DISABLED=1']
        identifier=docker(*args,images['roles'][role]['id'])
        if role=='frontend':docker('network','connect','bridge',name)
        started[role]={'name':name,'id':identifier,'image':images['roles'][role]['id']}
        with httpx.Client(trust_env=False,timeout=3) as client:
            deadline=time.monotonic()+80
            while time.monotonic()<deadline:
                try:
                    if role=='frontend':
                        if client.get(f'http://127.0.0.1:{PORTS[role]}/readyz').status_code==200:break
                    else:
                        check=subprocess.run(['docker','exec',name,'python','-c',
                            f"import urllib.request;assert urllib.request.urlopen('http://127.0.0.1:{port}/health',timeout=2).status==200"],capture_output=True)
                        if check.returncode==0:break
                except httpx.HTTPError:pass
                time.sleep(.5)
            else:raise RuntimeError(role+' did not become ready')
        print(label,mode,role,'ready',flush=True)
    save(f'stack-{label}-{mode}.json',{'prefix':prefix,'roles':started,'mode':mode,'ai_provider_limit':0})


def stop(label,mode):
    record=json.loads((OUT/f'stack-{label}-{mode}.json').read_text(encoding='utf-8'))
    for role,row in reversed(list(record['roles'].items())):
        assert docker('inspect',row['name'],'--format','{{.Id}}')==row['id']
        if role!='frontend':
            subprocess.run(['docker','cp',row['name']+':/tmp/redis-probe.jsonl',str(OUT/f'{label}-{mode}-{role}-redis.jsonl')],capture_output=True)
        (OUT/f'{label}-{mode}-{role}.log').write_text(docker('logs',row['name']),encoding='utf-8')
        docker('stop',row['name'])
    print('stopped',label,mode)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['build','infra','start','stop','assets'])
    p.add_argument('--label',default='candidate');p.add_argument('--mode',default='quality');p.add_argument('--ids',nargs='*')
    a=p.parse_args();OUT.mkdir(exist_ok=True)
    if a.action=='build':build(a.label)
    elif a.action=='infra':infra()
    elif a.action=='assets':seed_assets(a.ids)
    else:{'start':start,'stop':stop}[a.action](a.label,a.mode)
