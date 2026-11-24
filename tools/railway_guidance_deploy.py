"""Deploy only a committed guidance candidate to the three existing V1 roles."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

import httpx
from dotenv import dotenv_values

from railway_control import cli, api, PROJECT, ENVIRONMENT, WORKSPACE
from railway_source import PREFIXES, EXACT
from railway_demo_prepare import service_rows, remote
from railway_guidance_release import OUT, ROLES, save, CODE_PROBE

ROOT=Path(__file__).resolve().parents[1]
BRANCH='codex/v1-search-guidance-20261124'
CUSTOMER='https://frontend-production-4a46f225.up.railway.app'


def read(name):return json.loads((OUT/(name+'.json')).read_text(encoding='utf-8'))


def export():
    sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()
    assert branch==BRANCH
    target=subprocess.check_output(['git','ls-remote','origin','refs/heads/'+BRANCH],cwd=ROOT,text=True)
    assert target.split()[0]==sha,'remote candidate differs'
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only',sha],cwd=ROOT,text=True,encoding='utf-8').splitlines()
    selected=[p for p in paths if p in EXACT or p.startswith(PREFIXES+('frontend/public/',))
        or p.startswith('requirements-') and p.endswith('.txt')
        or p.startswith('evaluation/') and '/' not in p[len('evaluation/'):] and p.endswith(('.py','.jsonl'))
        or p.startswith(('frontend/tsconfig','frontend/vite.config'))]
    assert not any(p.startswith(('data/','tmp/','output/','.env','.aws/')) or '.env' in Path(p).parts for p in selected)
    folder=OUT/('source-'+sha);folder.mkdir(exist_ok=False)
    archive=subprocess.check_output(['git','archive','--format=tar',sha,'--',*selected],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            if member.isdir():continue
            assert member.isfile() and member.name in selected
            file=folder/member.name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(tar.extractfile(member).read())
    rows=[{'file':p,'sha256':hashlib.sha256((folder/p).read_bytes()).hexdigest()} for p in selected]
    save('source',{'sha':sha,'branch':branch,'folder':str(folder),'files':rows})
    print(json.dumps({'sha':sha,'files':len(rows),'folder':str(folder)}))


def deploy(role):
    source=read('source');baseline=read('pre-deploy');rows,_=service_rows()
    assert role in ROLES and rows[role]['service']==baseline['services'][role]['service']
    assert rows[role]['deployment']==baseline['services'][role]['deployment'],'role changed since rollback baseline'
    if role!='search-engine':
        previous=ROLES[ROLES.index(role)-1]
        assert read('checked-'+previous)['pass'],'previous stage not verified'
    folder=Path(source['folder'])
    assert all(hashlib.sha256((folder/x['file']).read_bytes()).hexdigest()==x['sha256'] for x in source['files'])
    output=cli(['up',str(folder),'--path-as-root','--project',PROJECT,'--environment',ENVIRONMENT,
        '--service',rows[role]['service'],'--detach','--json','--message','V1 search guidance '+source['sha']])
    # No signed upload URL or arbitrary CLI response is written to evidence.
    rows,_=service_rows()
    save('uploaded-'+role,{'sha':source['sha'],'service':role,'deployment':rows[role],
        'cli_output_bytes':len(output),'cli_output_sha256':hashlib.sha256(output.encode()).hexdigest()})
    print(json.dumps({'role':role,'sha':source['sha'],'deployment':rows[role]}))


def check(role):
    source=read('source');rows,volumes=service_rows();baseline=read('pre-deploy')
    assert rows[role]['status']=='SUCCESS','wait for Railway healthy success'
    assert rows[role]['deployment']!=baseline['services'][role]['deployment'],'not a new release'
    secret=dotenv_values(ROOT/'data/runtime/railway-20261123/demo-access.env',interpolate=False)['DEMO_PASSWORD']
    result={'role':role,'deployment':rows[role],'volumes':volumes}
    with httpx.Client(auth=('viewer',secret),timeout=15,trust_env=False) as client:
        health=client.get(CUSTOMER+'/health');result['health']={'status':health.status_code,'body':health.json()}
        response=client.post(CUSTOMER+'/api/personalized-search',json={
            'user_id':'railway-guidance-stage-'+role+'-20261124','query':'바지','top_k':12,'target_audience':'all','personalization_weight':.7})
        body=response.json();result['search']={'status':response.status_code,'body':body}
        result['pass']=health.status_code==200 and health.json().get('catalog_version')=='v20261119-2200' and response.status_code==200 and len(body.get('similarity_results',[]))>0 and body.get('ai',{}).get('provider_calls')==0
        result['pass'] &= any(t.get('stage')=='Q6' and 'conditions' in t for t in body.get('trace',[]))
        if role=='frontend':
            import re
            index=client.get(CUSTOMER+'/');assets=re.findall(r'(?:src|href)="(/assets/[^"?#]+\.(?:js|css))"',index.text)
            result['assets']={'index.html':hashlib.sha256(index.content).hexdigest()}
            for asset in assets:
                value=client.get(CUSTOMER+asset);assert value.status_code==200
                result['assets'][asset.lstrip('/')]=hashlib.sha256(value.content).hexdigest()
            result['local_asset_match']=all((OUT/'dist'/p).is_file() and hashlib.sha256((OUT/'dist'/p).read_bytes()).hexdigest()==h for p,h in result['assets'].items())
            result['pass'] &= result['local_asset_match']
    if role!='frontend':
        code=remote(rows[role]['instance'],CODE_PROBE)
        expected={x['file']:x['sha256'] for x in source['files']}
        result['runtime_code']=code
        result['code_mismatch']=[p for p,h in code['files'].items() if p in expected and expected[p]!=h]
        result['pass'] &= not result['code_mismatch'] and code['current']=='v20261119-2200'
    save('checked-'+role,result)
    print(json.dumps({'role':role,'pass':result['pass'],'deployment':rows[role]['deployment'],'search_status':result['search']['status'],'request_id':body.get('request_id')}))
    if not result['pass']:raise SystemExit(1)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['export','deploy','check','status','rollback-schema']);p.add_argument('--role',choices=ROLES)
    a=p.parse_args()
    if a.action=='export':export()
    elif a.action=='deploy':deploy(a.role)
    elif a.action=='check':check(a.role)
    elif a.action=='status':
        rows,_=service_rows();print(json.dumps({k:{n:v[n] for n in ('deployment','status','image')} for k,v in rows.items() if k in ROLES}))
    else:
        data=api('query { __type(name:"Mutation") { fields { name args { name type { kind name ofType { kind name } } } } } }')
        relevant=[x for x in data['__type']['fields'] if x['name'] in ('deploymentRollback','deploymentRedeploy')]
        save('rollback-schema',relevant);print(json.dumps(relevant))
