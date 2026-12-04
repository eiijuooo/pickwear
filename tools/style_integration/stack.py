"""Dedicated real HTTP/Redis7.4/nginx candidate; all runtime AI limits zero."""
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
import httpx
from dotenv import dotenv_values
from common.style_policy import calculate, policy
from .paths import ROOT, OUT, save

NAME='pw-style-v2-20261130'
NETWORK=NAME
STATE=ROOT/'tmp/v1-demo-candidate-20261126/state'
PRIVATE=ROOT/'tmp/style-integration-20261130'
PORTS={'rec':20403,'search':20402,'gateway':20400,'frontend':19701,'redis':16430}
READY_TIMEOUT=120
READY_POLL_INTERVAL=.5
FEATURE_FIXTURES={
 '4294836':['sweat_structure','regular_outline','rib_trim','sport_stripes'],
 '6064496':['cargo_pockets','oversized_outline','washed_surface','straight_work_cut'],
 '1149329':['pressed_line','regular_outline','plain_surface','continuous_panel'],
 '865862':['lapel_tailoring','regular_outline','plain_surface'],
 '5339819':['utility_pockets','straight_work_cut','plain_surface'],
 '2383020':['utility_pockets','straight_work_cut','plain_surface'],
 '2183513':['zip_standcollar','sport_stripes','rib_trim'],
 '5933939':['ruffle_detail','gathered_volume','rounded_collar'],
 '3487594':['plain_surface','regular_outline'],
 '3858238':['shirt_structure','regular_outline','plain_surface'],
 '4265170':['sweat_structure','large_graphic','oversized_outline','rib_trim'],
 '4057918':['plain_surface','regular_outline']}

def docker(*args,data=None):
    return subprocess.check_output(['docker',*args],input=data,text=True,encoding='utf8').strip()

def fixtures():
    p=policy();items={}
    for key,visible in FEATURE_FIXTURES.items():
        observation={f:'present' if f in visible else 'unobservable' for f in p['features']}
        items[key]={'item_id':key,**calculate(observation),'publication':'fixture'}
    save(OUT/'fixture-labels.json',{'catalog_version':'v20261125-0215','policy_version':p['version'],
        'label_version':'fixture-v4-20261130','scope':'test_fixture_not_ai_quality','items':items})

def build():
    fixtures();images={}
    for role,file in [('backend','infra/railway/backend.Dockerfile'),('frontend','infra/railway/frontend.Dockerfile')]:
        log=OUT/(role+'-build.log')
        args=['docker','build','-f',file,'-t',NAME+':'+role]
        if role=='frontend':args+=['--build-arg','VITE_STYLE_V2=1']
        with log.open('w',encoding='utf8') as stream:
            subprocess.run([*args,'.'],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=True)
        images[role]=docker('image','inspect',NAME+':'+role,'--format','{{.Id}}')
        print(role,images[role],flush=True)
    save(OUT/'images.json',images)

def start(refresh=False, seed_caches=False):
    assert (STATE/'index/current').read_text().strip()=='v20261125-0215'
    PRIVATE.mkdir(exist_ok=True)
    names=docker('ps','-a','--format','{{.Names}}').splitlines()
    if NETWORK not in docker('network','ls','--format','{{.Name}}').splitlines():
        docker('network','create',NETWORK)
    if refresh:
        for role in ('frontend','gateway','search','rec'):
            if NAME+'-'+role in names:docker('rm','-f',NAME+'-'+role)
        names=docker('ps','-a','--format','{{.Names}}').splitlines()
    if NAME+'-redis' not in names:
        docker('run','-d','--name',NAME+'-redis','--network',NETWORK,'-p',f'127.0.0.1:{PORTS["redis"]}:6379',
               'redis:7.4-alpine','redis-server','--appendonly','yes')
    # Reuse only the previous isolated image store. Never restart production.
    minio='pw-demo-candidate-20261126-minio'
    if docker('inspect',minio,'--format','{{.State.Running}}')!='true':docker('start',minio)
    for target in (minio,NAME+'-redis'):
        networks=json.loads(docker('inspect',target,'--format','{{json .NetworkSettings.Networks}}'))
        if NETWORK not in networks:
            docker('network','connect',*(['--alias','minio'] if target==minio else []),NETWORK,target)
    cfg=dict(dotenv_values(ROOT/'tmp/v1-demo-candidate-20261126/runtime.env'))
    cfg.update(STYLE_RUNTIME='isolated',STYLE_V2_ENABLED='1',STYLE_LABEL_PATH='/review/fixture-labels.json',STYLE_ALLOW_FIXTURE='1',
        DATA_DIR='/state',REDIS_URL=f'redis://{NAME}-redis:6379/0',REDIS_KEY_PREFIX='style-v2-review:',
        SEARCH_ENGINE_URL=f'http://{NAME}-search:8002',REC_MODELS_URL=f'http://{NAME}-rec:8003',
        AI_DISABLED='0',LLM_API_KEY='isolated-no-provider',AI_RUN_ID=NAME,AI_RUN_EMBEDDING_LIMIT='0',
        AI_RUN_GENERATION_LIMIT='0',AI_DAILY_LIMIT='0',CT_RUN_EVAL='0',BOOTSTRAP_ONLY='0',
        GENERATION_MODEL='gemini-3.1-flash-lite',GENERATION_THINKING_LEVEL='MINIMAL',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    real = OUT/'real-label-candidate.json'
    if real.exists():
        artifact=json.loads(real.read_text(encoding='utf8'))
        cfg.update(STYLE_LABEL_PATH='/review/real-label-candidate.json',STYLE_ALLOW_FIXTURE='0',
            STYLE_ALLOW_REVIEW='1',STYLE_LABEL_SHA256=hashlib.sha256(real.read_bytes()).hexdigest(),
            STYLE_LABEL_VERSION=artifact['label_version'])
    env=PRIVATE/'runtime.env';env.write_text(''.join(f'{k}={v}\n' for k,v in cfg.items()),encoding='utf8')
    for role,app,port in [('rec','rec-models',8003),('search','search-engine',8002),('gateway','api-gateway',8000)]:
        if NAME+'-'+role in names:continue
        docker('run','-d','--name',NAME+'-'+role,'--network',NETWORK,'--env-file',str(env),
            '-e','APP_ROLE='+app,'-e','PORT='+str(port),'-p',f'127.0.0.1:{PORTS[role]}:{port}',
            '--mount',f'type=bind,source={STATE},target=/state,readonly',
            '--mount',f'type=bind,source={OUT},target=/review,readonly',NAME+':backend')
    # Existing successful vectors only; source records and operating caches untouched.
    caches={}
    for path in (ROOT/'tmp/search-a4-20261127').glob('*.json'):
        caches.update(json.loads(path.read_text(encoding='utf8')).get('success_cache',{}))
    code="import json,sys,os,redis;v=json.load(sys.stdin);r=redis.Redis.from_url(os.environ['REDIS_URL'],socket_timeout=5,socket_connect_timeout=5);p=r.pipeline();[p.set(os.environ['REDIS_KEY_PREFIX']+k,json.dumps(x),ex=86400) for k,x in v.items()];p.execute();print(len(v))"
    count=docker('exec','-i',NAME+'-search','python','-c',code,data=json.dumps(caches)) if seed_caches else 0
    nginx=(ROOT/'frontend/nginx.conf').read_text(encoding='utf8').replace('set $gateway_address api-gateway:8000;',f'set $gateway_address {NAME}-gateway:8000;')
    nginx=nginx.replace(' location /api/ {',' location ^~ /api/admin { return 404; }\n location /api/ {')
    (PRIVATE/'nginx.conf').write_text(nginx,encoding='utf8')
    if NAME+'-frontend' not in names:
        docker('run','-d','--name',NAME+'-frontend','--network',NETWORK,'-p',f'127.0.0.1:{PORTS["frontend"]}:3000',
            '--mount',f'type=bind,source={PRIVATE/"nginx.conf"},target=/etc/nginx/conf.d/default.conf,readonly',
            '--entrypoint','/docker-entrypoint.sh',NAME+':frontend','nginx','-g','daemon off;')
    health={}
    with httpx.Client(timeout=5,trust_env=False) as client:
        for role in ('rec','search','gateway'):
            deadline=time.monotonic()+READY_TIMEOUT
            while time.monotonic()<deadline:
                try:
                    response=client.get(f'http://127.0.0.1:{PORTS[role]}/health')
                    if response.status_code==200:
                        health[role]=response.json();break
                except httpx.HTTPError:pass
                time.sleep(READY_POLL_INTERVAL)
            else:raise RuntimeError(role+' unavailable; inspect logs, no automatic restart')
    save(OUT/'stack.json',{'roles':PORTS,'cache_entries_seeded':int(count),'existing_cache_ttl_modified':bool(seed_caches),'health':health,'supplier_limits':0,
        'images':{role:docker('inspect',NAME+'-'+role,'--format','{{.Image}}') for role in PORTS}})
    print('candidate http://127.0.0.1:19701, real HTTP APIs, zero runtime supplier capacity')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','start','refresh','fixtures']);args=parser.parse_args()
    {'build':build,'start':start,'refresh':lambda:start(True),'fixtures':fixtures}[args.action]()
