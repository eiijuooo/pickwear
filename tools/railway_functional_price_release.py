"""Explicit four-role functional release. No variables, volumes or price mutations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import httpx
from dotenv import dotenv_values
from railway_control import api, cli, PROJECT, ENVIRONMENT, inventory
from railway_demo_prepare import remote, service_rows, STATS
from railway_demo_readiness import http_checks, photo_cache
from railway_guidance_release import settings, CODE_PROBE
from railway_source import PREFIXES, EXACT

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/railway-functional-price-release-20261125'
ROLES=('rec-models','search-engine','api-gateway','frontend')
CATALOG='v20261119-2200'
CUSTOMER='https://frontend-production-4a46f225.up.railway.app'
BRANCH='codex/v1-price-preview-20261124'


def read(name):return json.loads((OUT/(name+'.json')).read_text(encoding='utf-8'))
def save(name,value):
    OUT.mkdir(exist_ok=True)
    with (OUT/(name+'.json')).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def deployment(dep):
    return api('query($id:String!) { deployment(id:$id) { id status canRedeploy canRollback } }',{'id':dep})['deployment']


def observe(label):
    rows,volumes=service_rows()
    data={'at':datetime.now(timezone.utc).isoformat(),'project':PROJECT,'environment':ENVIRONMENT,
          'services':rows,'volumes':volumes}
    env=next(e['node'] for e in inventory()['environments']['edges'] if e['node']['id']==ENVIRONMENT)
    data['service_settings']={e['node']['serviceName']:{k:v for k,v in e['node'].items() if k in
        ('healthcheckPath','source','rootDirectory','startCommand','buildCommand','restartPolicyType',
         'sleepApplication','numReplicas','region','domains')} for e in env['serviceInstances']['edges']}
    with ThreadPoolExecutor(3) as pool:
        jobs={role:pool.submit(settings,rows[role]['service']) for role in (*ROLES,'ct-pipeline')}
        data['variables']={r:f.result() for r,f in jobs.items()}
    with ThreadPoolExecutor(3) as pool:
        jobs={'ledger':pool.submit(remote,rows['api-gateway']['instance'],STATS),
              'photo_cache':pool.submit(photo_cache,rows['search-engine']['instance']),
              'gateway_cache':pool.submit(photo_cache,rows['api-gateway']['instance']),
              'http':pool.submit(http_checks)}
        data.update({k:f.result() for k,f in jobs.items()})
    data['rollback']={r:deployment(rows[r]['deployment']) for r in ROLES}
    for r in ROLES[:-1]:data.setdefault('runtime',{})[r]=remote(rows[r]['instance'],CODE_PROBE)
    save(label,data)
    print(json.dumps({'file':str(OUT/(label+'.json')),'statuses':{k:v['status'] for k,v in rows.items()},
        'rollback':data['rollback'],'ledger':data['ledger'],'photo_cache':data['photo_cache'],
        'http_pass':data['http']['pass']},ensure_ascii=False))


def export():
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()
    assert branch==BRANCH
    remote_head=subprocess.check_output(['git','ls-remote','origin','refs/heads/'+BRANCH],cwd=ROOT,text=True).split()[0]
    assert head==remote_head
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only',head],cwd=ROOT,text=True).splitlines()
    selected=[p for p in paths if p in EXACT or p.startswith(PREFIXES)
        or p.startswith('requirements-') and p.endswith('.txt')
        or p.startswith('evaluation/') and '/' not in p[11:] and p.endswith(('.py','.jsonl'))
        or p.startswith(('frontend/tsconfig','frontend/vite.config'))]
    selected=[p for p in selected if not p.startswith('infra/railway/price-refresh')]
    assert not any(p.startswith(('data/','tmp/','output/','.env','.aws/')) for p in selected)
    folder=OUT/('source-'+head);folder.mkdir(exist_ok=False)
    archive=subprocess.check_output(['git','archive','--format=tar',head,'--',*selected],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:
        for m in t:
            if m.isdir():continue
            assert m.isfile() and m.name in selected
            f=folder/m.name;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(t.extractfile(m).read())
    save('source',{'sha':head,'branch':branch,'folder':str(folder),
        'archive_sha256':hashlib.sha256(archive).hexdigest(),
        'files':[{'file':p,'sha256':sha(folder/p)} for p in selected]})
    print(json.dumps({'sha':head,'files':len(selected),'folder':str(folder)}))


def deploy(role):
    source=read('source');before=read('pre-deploy');rows,_=service_rows()
    assert rows[role]['service']==before['services'][role]['service']
    assert rows[role]['deployment']==before['services'][role]['deployment']
    if role!=ROLES[0]:assert read('checked-'+ROLES[ROLES.index(role)-1])['pass']
    folder=Path(source['folder'])
    assert all(sha(folder/r['file'])==r['sha256'] for r in source['files'])
    output=cli(['up',str(folder),'--path-as-root','--project',PROJECT,'--environment',ENVIRONMENT,
        '--service',rows[role]['service'],'--detach','--json','--message','V1 functional '+source['sha']])
    rows,_=service_rows()
    save('uploaded-'+role,{'source_sha':source['sha'],'role':role,'deployment':rows[role],
                          'cli_output_sha256':hashlib.sha256(output.encode()).hexdigest()})
    print(json.dumps(rows[role]))


def check(role):
    source=read('source');before=read('pre-deploy');rows,volumes=service_rows()
    assert rows[role]['status']=='SUCCESS' and rows[role]['deployment']!=before['services'][role]['deployment']
    assert sorted(volumes,key=lambda v:v['id'])==sorted(before['volumes'],key=lambda v:v['id'])
    password=dotenv_values(ROOT/'data/runtime/railway-20261123/demo-access.env',interpolate=False)['DEMO_PASSWORD']
    proof={'role':role,'deployment':rows[role],'volumes':volumes,'source_sha':source['sha']}
    with httpx.Client(auth=('viewer',password),timeout=20,trust_env=False) as client:
        health=client.get(CUSTOMER+'/health');proof['health']={'status':health.status_code,'body':health.json()}
        result=client.post(CUSTOMER+'/api/personalized-search',json={
            'user_id':'release-20261125-'+role,'query':'바지','top_k':12,'target_audience':'all','personalization_weight':.7})
        body=result.json();proof['search']={'status':result.status_code,'body':body}
        proof['pass']=health.status_code==200 and health.json().get('status')=='ok' and health.json().get('catalog_version')==CATALOG
        proof['pass'] &= result.status_code==200 and len(body.get('similarity_results',[]))==12 and body.get('ai',{}).get('provider_calls')==0
        if role=='frontend':
            index=client.get(CUSTOMER+'/');assets=re.findall(r'(?:src|href)="(/assets/[^"?#]+\.(?:js|css))"',index.text)
            proof['assets']={'index.html':hashlib.sha256(index.content).hexdigest()}
            for name in assets:
                value=client.get(CUSTOMER+name);assert value.status_code==200
                proof['assets'][name.lstrip('/')]=hashlib.sha256(value.content).hexdigest()
            proof['bundle_match']=all(sha(ROOT/'frontend/dist'/p)==h for p,h in proof['assets'].items())
            proof['pass'] &= proof['bundle_match']
    if role!='frontend':
        runtime=remote(rows[role]['instance'],CODE_PROBE);expected={x['file']:x['sha256'] for x in source['files']}
        proof['runtime']=runtime;proof['code_mismatch']=[p for p,h in runtime['files'].items() if p in expected and expected[p]!=h]
        proof['pass'] &= not proof['code_mismatch'] and runtime['current']==CATALOG
    proof['rollback_target']=deployment(before['services'][role]['deployment'])
    assert proof['rollback_target']['canRollback'] or proof['rollback_target']['canRedeploy'],'previous image unavailable'
    save('checked-'+role,proof)
    print(json.dumps({'role':role,'pass':proof['pass'],'deployment':rows[role]['deployment'],'request_id':body.get('request_id'),
                      'rollback':proof['rollback_target']}))
    assert proof['pass']


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['observe','export','deploy','check','status']);p.add_argument('--label');p.add_argument('--role',choices=ROLES)
    a=p.parse_args()
    if a.action=='observe':observe(a.label)
    elif a.action=='export':export()
    elif a.action=='deploy':deploy(a.role)
    elif a.action=='check':check(a.role)
    else:
        rows,_=service_rows();print(json.dumps({r:rows[r] for r in ROLES}))
