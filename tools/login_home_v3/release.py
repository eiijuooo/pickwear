"""Frontend-only release. Never mutates Railway variables or backend services."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import httpx

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/login-home-v3-20261209'
GIT='/Users/ga-eun/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/fallback/git'
CLI=ROOT/'tmp/railway-cli-macos/node_modules/@railway/cli/bin/railway'
PROJECT='d8d49332-064e-44eb-b0e0-92b2710a192c'
ENV='cd8186ce-59e9-483b-a169-979c1b2a0072'
URL='https://frontend-production-4a46f225.up.railway.app'
ROLES=('frontend','api-gateway','search-engine','rec-models','dashboard')
SAFE=('RAILWAY_DOCKERFILE_PATH','VITE_STYLE_V2','VITE_ACCOUNT_AUTH','SITE_AUTH_ENABLED',
      'STYLE_RUNTIME','STYLE_LABEL_VERSION','STYLE_LABEL_SHA256','STYLE_RANK_BONUS','OUTFIT_SELECTION_POLICY','DATA_DIR',
      'ACCOUNT_AUTH_ENABLED','AI_RUN_EMBEDDING_LIMIT','AI_RUN_GENERATION_LIMIT','AI_DAILY_LIMIT')

def now():return datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
def digest(data):return hashlib.sha256(data).hexdigest()
def fingerprint(data):return digest(json.dumps(data,sort_keys=True).encode())
def save(name,data):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def read(name):return json.loads((OUT/name).read_text())
def cli(args,stdin=None):
    r=subprocess.run([str(CLI),*args],input=stdin,capture_output=True,text=True,cwd=ROOT,timeout=120)
    if r.returncode:raise RuntimeError('Railway command failed; output withheld')
    return r.stdout

def api(query,variables):
    r=json.loads(cli(['api',query,'--variables','@-','--compact','--allow-errors'],json.dumps(variables)))
    if r.get('errors'):raise RuntimeError('Railway API failed; output withheld')
    return r['data']

def inventory():
    data=json.loads(cli(['status','--project',PROJECT,'--environment',ENV,'--json']))
    assert data['id']==PROJECT
    env=next(e['node'] for e in data['environments']['edges'] if e['node']['id']==ENV)
    rows={}
    for edge in env['serviceInstances']['edges']:
        r=edge['node'];d=r['latestDeployment'];meta=d.get('meta') or {}
        rows[r['serviceName']]={'service':r['serviceId'],'instance':r['id'],'deployment':d['id'],
            'status':d['status'],'image':meta.get('imageDigest'),'source':meta.get('commitHash'),
            'message':meta.get('message'),'created_at':d['createdAt']}
    volumes=[{k:e['node'][k] for k in ('id','serviceId','mountPath','state')} for e in env['volumeInstances']['edges']]
    return rows,volumes

def settings(rows):
    result={}
    for role in ROLES:
        values=json.loads(cli(['variables','--project',PROJECT,'--environment',ENV,'--service',rows[role]['service'],'--json']))
        # System deployment metadata changes on redeploy; user configuration must not.
        config={k:v for k,v in values.items() if not k.startswith('RAILWAY_GIT_') and k not in ('RAILWAY_DEPLOYMENT_ID','RAILWAY_REPLICA_ID')}
        result[role]={'sha256':fingerprint(config),'public':{k:config[k] for k in SAFE if k in config}}
    return result

def public():
    with httpx.Client(base_url=URL,timeout=30,trust_env=False) as c:
        html=c.get('/');html.raise_for_status()
        assets={}
        for name in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',html.text):
            r=c.get(name);r.raise_for_status();assets[name]=digest(r.content)
        health=c.get('/health');health.raise_for_status();h=health.json()
        return {'html_sha256':digest(html.content),'assets':assets,
            'health':{k:h[k] for k in ('status','catalog_version') if k in h},
            'font_stylesheet':bool('fonts.googleapis.com/css2' in html.text),
            'guest_status':html.status_code,'basic_challenge':bool(html.headers.get('www-authenticate'))}

def freeze():
    assert not (OUT/'predeploy.json').exists(),'Preserve existing baseline'
    rows,volumes=inventory();assert rows['frontend']['status']=='SUCCESS'
    config=settings(rows);p=public()
    previous=ROOT/'output/burgundy-theme-20261209/release-manifest.json'
    source=rows['frontend']['source']
    if not source and previous.exists():
        old=json.loads(previous.read_text())
        if old.get('frontend',{}).get('deployment')==rows['frontend']['deployment']:source=old['source'];assert p['assets']==old['public']['assets'],'baseline bundle mismatch'
    # Current source is also verified against the retained public bundle, not guessed from working HEAD.
    save('predeploy.json',{'at_kst':now(),'services':rows,'volumes':volumes,'settings':config,
        'public':p,'frontend_source':source,'frontend_only':True,'config_changes':False})
    print(json.dumps({'frozen_frontend':rows['frontend'],'source':source,'public':p},ensure_ascii=False))

def protected(rows,volumes):
    before=read('predeploy.json');assert volumes==before['volumes'],'volume state changed'
    for role in set(rows)-{'frontend'}:assert rows[role]==before['services'][role],role+' deployment changed'
    assert settings(rows)==before['settings'],'runtime configuration changed'

def stage(source):
    assert re.fullmatch('[0-9a-f]{40}',source)
    names=subprocess.check_output([GIT,'ls-tree','-r','--name-only',source],text=True,cwd=ROOT).splitlines()
    exact={'.dockerignore','frontend/package.json','frontend/package-lock.json','frontend/index.html',
           'infra/railway/frontend.Dockerfile','infra/railway/frontend.conf.template','infra/railway/frontend-start.sh'}
    names=[n for n in names if n in exact or n.startswith(('frontend/src/','frontend/tsconfig','frontend/vite.config'))]
    directory=ROOT/'tmp/login-home-v3-release'/source;directory.mkdir(parents=True,exist_ok=True)
    raw=subprocess.check_output([GIT,'archive','--format=tar',source,'--',*names],cwd=ROOT)
    files={}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for entry in archive:
            if not entry.isfile():continue
            assert entry.name in names
            body=archive.extractfile(entry).read();dest=(directory/entry.name).resolve()
            assert directory.resolve() in dest.parents
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(body);files[entry.name]=digest(body)
    assert not any(any(x in n.lower() for x in ('.env','.sqlite','-wal','-shm','backup','node_modules','handoff')) for n in files)
    assert not any(n.startswith(('api_gateway/','data/','common/','rec_models/','search_engine/')) for n in files)
    save('transfer-inventory.json',{'source':source,'directory':str(directory),'files':files,
       'destination_project':PROJECT,'service':'frontend','secrets_or_user_data_included':False})
    print(json.dumps({'staged':source,'files':len(files),'frontend_only':True}))

def deploy():
    assert not (OUT/'submission.json').exists(),'Do not submit twice'
    rows,volumes=inventory();protected(rows,volumes)
    before=read('predeploy.json');assert rows['frontend']==before['services']['frontend']
    inv=read('transfer-inventory.json');directory=Path(inv['directory'])
    assert {p.relative_to(directory).as_posix():digest(p.read_bytes()) for p in directory.rglob('*') if p.is_file()}==inv['files']
    result=cli(['up',str(directory),'--path-as-root','--no-gitignore','--project',PROJECT,'--environment',ENV,
        '--service',rows['frontend']['service'],'--detach','--json','--message','Pickwear login home v3 '+inv['source']])
    save('submission.json',{'at_kst':now(),'response':json.loads(result),'source':inv['source']})
    print(json.dumps({'submitted':'frontend','source':inv['source']}))

def status():
    rows,_=inventory();print(json.dumps(rows['frontend']))

def verify():
    rows,volumes=inventory();protected(rows,volumes);assert rows['frontend']['status']=='SUCCESS'
    before=read('predeploy.json');assert rows['frontend']['deployment']!=before['services']['frontend']['deployment']
    actual=public();assert actual['health']==before['public']['health'],'backend health changed'
    expected=read('build-manifest.json')['assets'];assert actual['assets']==expected,'deployed bundle differs'
    assert actual['font_stylesheet'] and not actual['basic_challenge']
    checks={}
    with httpx.Client(base_url=URL,timeout=30,trust_env=False) as c:
        for path,expected_status in [('/readyz',200),('/api/account/me',200),('/api/closet',401),('/api/wishlist',401),('/api/admin/stats',404),('/api/images/5678982?size=thumb',200)]:
            r=c.get(path);checks[path]={'status':r.status_code,'expected':expected_status};assert r.status_code==expected_status,path
            if path=='/api/account/me':assert r.json()['member'] is None
    save('release-manifest.json',{'source':read('transfer-inventory.json')['source'],'at_kst':now(),
       'state':'https_verified_pending_browser','frontend':rows['frontend'],'public':actual,'checks':checks,
       'rollback':before['services']['frontend'],'rollback_source':before['frontend_source'],
       'backend_deployments_unchanged':True,'settings_unchanged':True,'volumes_unchanged':True,
       'ai_provider_calls':0,'local_existing_services_changed':False,'production_member_flows':'human verification pending'})
    print(json.dumps({'frontend':rows['frontend'],'public':actual,'checks':checks}))

def rollback():
    before=read('predeploy.json');rows,volumes=inventory();protected(rows,volumes)
    result=api('mutation($id:String!){deploymentRedeploy(id:$id,usePreviousImageTag:true){id status}}',{'id':before['services']['frontend']['deployment']})
    save('rollback.json',{'at_kst':now(),'expected_image':before['services']['frontend']['image'],'result':result})
    print(json.dumps({'rollback_submitted':True,'expected_image':before['services']['frontend']['image']}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['freeze','stage','deploy','status','verify','rollback']);p.add_argument('--source');a=p.parse_args()
    if a.action=='stage':stage(a.source)
    else:globals()[a.action]()
