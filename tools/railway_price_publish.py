"""Sealed price transfer/publication to existing role volumes; no AI or new resources.

Requires successful functional HTTPS verification and a manually reviewed selection.
Credentials travel through private SSH stdin only, never CLI arguments or files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
from datetime import datetime,timezone
from railway_control import api,cli,PROJECT,ENVIRONMENT
from railway_demo_prepare import service_rows,remote
from railway_functional_price_release import OUT,read,save,sha,ROLES,ROOT
from catalog_readiness import assess, probe_code, external_health

PRICE_ROLES=ROLES[:-1]
BASE='v20261119-2200'
REMOTE='/state/price-release-20261125'
PORTS={'rec-models':8003,'search-engine':8002,'api-gateway':8000}
MIN_FREE_BYTES=300_000_000


def ssh_input(instance,code):
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
        '-o','ConnectTimeout=12','-i',str(Path.home()/'.ssh/id_ed25519'),instance+'@ssh.railway.com',
        shlex.join(['python','-c','import sys;exec(sys.stdin.read())'])],input=code,
        capture_output=True,text=True,encoding='utf-8',timeout=150)
    if result.returncode:
        # Do not echo Python source or stderr: it can contain a private in-memory setting.
        raise RuntimeError('private maintenance failed; stderr SHA '+hashlib.sha256(result.stderr.encode()).hexdigest())
    return json.loads(result.stdout)


def prerequisite(require_success=True):
    selection=read('price-selection');source=read('source')
    assert read('functional-browser-pass')['pass']
    for r in ROLES:assert read('checked-'+r)['pass']
    folder=Path(selection['candidate']);assert sha(folder/'manifest.json')==selection['manifest_sha256']
    assert sha(Path(selection['plan']))==selection['plan_sha256']
    plan=json.loads(Path(selection['plan']).read_text(encoding='utf-8'))
    assert not plan['test_only'] and plan['base_version']==BASE
    rows,volumes=service_rows()
    assert sorted(volumes,key=lambda v:v['id'])==sorted(read('pre-deploy')['volumes'],key=lambda v:v['id'])
    for role in ROLES:
        expected=read('checked-'+role)['deployment']
        assert rows[role]['deployment']==expected['deployment'] and rows[role]['image']==expected['image']
        if require_success:assert rows[role]['status']=='SUCCESS'
    return selection,rows


def package():
    selection,_=prerequisite();folder=Path(selection['candidate'])
    target=OUT/'price-payload.tar.gz';assert not target.exists()
    previous=ROOT/'tmp/v1-price-review-20261125/maintenance-code.tar'
    assert sha(previous)=='c94eaebd2ffa9403ef09037868a01cf9cfbfa9733d4ee99decf5fc52aa8a2436'
    files={}
    with tarfile.open(target,'w:gz') as out:
        for p in sorted(folder.iterdir()):
            assert p.is_file() and not p.is_symlink()
            name='source/index/'+selection['version']+'/'+p.name
            out.add(p,arcname=name,recursive=False);files[name]=sha(p)
        with tarfile.open(previous) as old:
            for m in old:
                if m.isdir():continue
                assert m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts
                stream=old.extractfile(m);body=stream.read();m.name='maintenance/'+m.name
                import io
                out.addfile(m,io.BytesIO(body));files[m.name]=hashlib.sha256(body).hexdigest()
    save('price-package',{'file':str(target),'sha256':sha(target),'bytes':target.stat().st_size,'files':files})
    print(json.dumps({'bytes':target.stat().st_size,'sha256':sha(target),'files':len(files)}))


def stage_role(role):
    selection,rows=prerequisite();pkg=read('price-package');assert sha(Path(pkg['file']))==pkg['sha256']
    row=rows[role]
    capacity=remote(row['instance'],"import json,shutil,os;print(json.dumps({'data':os.environ['DATA_DIR'],'free':shutil.disk_usage('/state').free}))")
    assert capacity['data']=='/state/data' and capacity['free']>=MIN_FREE_BYTES
    remote(row['instance'],f"from pathlib import Path;import json;p=Path({REMOTE!r});p.mkdir(exist_ok=True);print(json.dumps({{'created':True}}))")
    receipt=cli(['service','files','--project',PROJECT,'--environment',ENVIRONMENT,'--service',row['service'],
                 'upload',pkg['file'],REMOTE+'/payload.tar.gz','--json'])
    code=f'''
import json,hashlib,tarfile,shutil,sys
from pathlib import Path
root=Path({REMOTE!r});archive=root/'payload.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=={pkg['sha256']!r}
expected={pkg['files']!r}
with tarfile.open(archive) as t:
 for m in t:
  assert m.isfile() and m.name in expected
  b=t.extractfile(m).read();assert hashlib.sha256(b).hexdigest()==expected[m.name]
  p=root/m.name;p.parent.mkdir(parents=True,exist_ok=True)
  if p.exists():assert p.read_bytes()==b
  else:p.write_bytes(b)
source=root/'source';base=source/'index'/{BASE!r};base.mkdir(exist_ok=True)
for n in ('manifest.json','items.parquet'):
 p=base/n;b=(Path('/state/data/index')/{BASE!r}/n).read_bytes()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
sys.path.insert(0,str(root/'maintenance'));sys.path.insert(1,'/app')
from tools.price_catalog_handoff import stage
result=stage(source,Path('/state/data'),{selection['version']!r},{selection['plan_sha256']!r},{BASE!r})
print(json.dumps(result))
'''
    result=ssh_input(row['instance'],code)
    save('price-staged-'+role,{'capacity':capacity,'receipt':result,'upload_receipt_sha256':hashlib.sha256(receipt.encode()).hexdigest()})
    print(json.dumps({'role':role,'status':result['status'],'version':result['version'],'files':len(result['files'])}))


def store_settings(instance):
    # Private transport return is consumed in memory, never included in evidence.
    return ssh_input(instance,"from dotenv import dotenv_values;import json;c=dotenv_values('/app/.env',interpolate=False);print(json.dumps({k:c[k] for k in ('OBJECT_STORE_ENDPOINT','OBJECT_STORE_BUCKET','OBJECT_STORE_ACCESS_KEY','OBJECT_STORE_SECRET_KEY')}))")


def switch(role,undo=False):
    selection,rows=prerequisite(require_success=not undo)
    staged=[read('price-staged-'+r)['receipt'] for r in PRICE_ROLES]
    assert all(s['files']==staged[0]['files'] for s in staged)
    cfg=store_settings(rows['api-gateway']['instance'])
    action=(f"rollback(data,{selection['version']!r},store)" if undo else
            f"activate(data,{selection['version']!r},{selection['plan_sha256']!r},{BASE!r},store)")
    code=f'''
import json,sys,hashlib
from pathlib import Path
sys.path.insert(0,{REMOTE!r}+'/maintenance');sys.path.insert(1,'/app')
from common.object_store import ObjectStore
from data_pipeline.price_catalog import activate,rollback
data=Path('/state/data');store=ObjectStore({cfg!r})
try:
 result={action}
 version=(data/'index/current').read_text().strip();m=data/'index'/version/'manifest.json'
 result['manifest_sha256']=hashlib.sha256(m.read_bytes()).hexdigest()
 print(json.dumps(result))
except Exception as e:print(json.dumps({{'failed':type(e).__name__}}))
'''
    result=ssh_input(rows[role]['instance'],code)
    label=('price-rollback-' if undo else 'price-activated-')+role
    if (OUT/(label+'.json')).exists():
        label+='-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    save(label,{'at':datetime.now(timezone.utc).isoformat(),'result':result})
    assert 'failed' not in result,result
    print(json.dumps({'role':role,**result}))


def restart(role):
    _,rows=prerequisite(require_success=False);dep=rows[role]['deployment']
    result=api('mutation($id:String!){deploymentRestart(id:$id)}',{'id':dep})
    label='price-restarted-'+role+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    save(label,{'at':datetime.now(timezone.utc).isoformat(),'deployment':dep,'result':result})
    print(json.dumps({'role':role,'deployment':dep,'restart_requested':True}))


def probe(label, expected_version='v20261125-0215', expected_manifest=None):
    rows,_=service_rows();results={}
    for role in PRICE_ROLES:
        try:
            results[role]=remote(rows[role]['instance'],probe_code(PORTS[role]))
        except Exception as error:
            results[role]={'observation_error':type(error).__name__,'deployment_status':rows[role]['status']}
    from dotenv import dotenv_values
    from railway_demo_readiness import CUSTOMER
    password=dotenv_values(ROOT/'data/runtime/railway-20261123/demo-access.env')['DEMO_PASSWORD']
    external=external_health(CUSTOMER,('viewer',password))
    decision=assess(results,expected_version,external,expected_manifest)
    save(label,{'observed_at':datetime.now(timezone.utc).isoformat(),'roles':results,'external':external,**decision})
    print(json.dumps(decision))
    return decision['ready']


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['package','stage','activate','rollback','restart','probe']);p.add_argument('--role',choices=PRICE_ROLES);p.add_argument('--label')
    p.add_argument('--expected-version',default='v20261125-0215')
    p.add_argument('--expected-manifest-sha',help='Reviewed published manifest SHA; read-only completion gate')
    a=p.parse_args()
    if a.action=='package':package()
    elif a.action=='stage':stage_role(a.role)
    elif a.action in ('activate','rollback'):switch(a.role,a.action=='rollback')
    elif a.action=='restart':restart(a.role)
    elif not probe(a.label,a.expected_version,a.expected_manifest_sha):raise SystemExit(1)
