"""Existing Railway project only. No local service or frontend mutation."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import os
import re
import subprocess
import sys
import httpx
from dotenv import dotenv_values
from .audit import ROOT,read,save,sha
from .recovery_plan import DEST

sys.path.insert(0,str(ROOT/'tools'))
import railway_control as railway
railway.CLI=ROOT/'tmp/railway-cli-macos/node_modules/@railway/cli/bin/railway'
PRIVATE=ROOT/'data/runtime/catalog-maintenance-20261209-r5'
CUSTOMER='https://frontend-production-4a46f225.up.railway.app'
ROLES=('rec-models','search-engine','api-gateway')
KEY=Path.home()/'.ssh/pickwear_railway_ed25519'
TIMEOUT=120
SAFE=('DATA_DIR','STYLE_RUNTIME','STYLE_LABEL_PATH','STYLE_LABEL_SHA256','STYLE_LABEL_VERSION',
    'SEARCH_COLOR_REVIEW_PATH','SEARCH_COLOR_SHA256','PRODUCT_PRESENTATION_PATH','PRODUCT_PRESENTATION_SHA256',
    'OUTFIT_SELECTION_POLICY','STYLE_RANK_BONUS','ACCOUNT_AUTH_ENABLED','ACCOUNT_DB_PATH','RAILWAY_DOCKERFILE_PATH')


def now():return datetime.now(ZoneInfo('Asia/Seoul')).isoformat()


def service_rows():
    data=json.loads(railway.cli(['status','--project',railway.PROJECT,'--environment',railway.ENVIRONMENT,'--json']))
    assert data['id']==railway.PROJECT
    env=next(x['node'] for x in data['environments']['edges'] if x['node']['id']==railway.ENVIRONMENT)
    rows={}
    for edge in env['serviceInstances']['edges']:
        r=edge['node'];d=r['latestDeployment']
        rows[r['serviceName']]={'service':r['serviceId'],'instance':r['id'],'deployment':d['id'],
            'status':d['status'],'image':d.get('meta',{}).get('imageDigest'),'created_at':d['createdAt'],'domains':r['domains']}
    volumes=[{k:e['node'][k] for k in ('id','serviceId','mountPath','state')} for e in env['volumeInstances']['edges']]
    return rows,volumes


def remote(instance,code):
    r=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12',
        '-i',str(KEY),instance+'@ssh.railway.com','python -'],input=code,capture_output=True,text=True,timeout=TIMEOUT)
    if r.returncode:raise RuntimeError('Railway remote script failed; sensitive output withheld')
    return json.loads(r.stdout)


def variables(role,rows):
    return json.loads(railway.cli(['variables','--project',railway.PROJECT,'--service',rows[role]['service'],'--environment',railway.ENVIRONMENT,'--json']))


def private(name,values):
    PRIVATE.mkdir(parents=True,exist_ok=True)
    path=PRIVATE/name
    if path.exists():assert dict(dotenv_values(path,interpolate=False))==values,'frozen private configuration changed'
    else:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(''.join(k+'='+json.dumps(v,ensure_ascii=False)+'\n' for k,v in values.items()))
    assert path.stat().st_mode&0o077==0


def frozen(role):return dict(dotenv_values(PRIVATE/(role+'.env'),interpolate=False))


def runtime(role,row):
    port={'rec-models':8003,'search-engine':8002,'api-gateway':8000}[role]
    code='''import os,json,hashlib,urllib.request
from pathlib import Path
from common.catalog import Catalog
from common.style_policy import StyleStore
c=Catalog(os.environ['DATA_DIR']);s=StyleStore(c) if ROLE!='search-engine' else None
h=json.load(urllib.request.urlopen('http://127.0.0.1:PORT/health',timeout=15))
print(json.dumps({'catalog':c.version,'health':h,'count':len(c.items),'labels':len(s.labels) if s else None,
 'label_sha256':os.environ.get('STYLE_LABEL_SHA256'),'policy':s.version if s else None,'bonus':s.bonus if s else None,
 'outfit_policy':os.environ.get('OUTFIT_SELECTION_POLICY'),'presentation':c.presentation_version,'colors':c.search_color_version,
 'items_sha256':hashlib.sha256((Path(os.environ['DATA_DIR'])/'index'/c.version/'items.parquet').read_bytes()).hexdigest(),
 'manifest_sha256':hashlib.sha256((Path(os.environ['DATA_DIR'])/'index'/c.version/'manifest.json').read_bytes()).hexdigest()}))
'''.replace('ROLE',repr(role)).replace('PORT',str(port))
    return remote(row['instance'],code)


def baseline():
    path=DEST/'predeploy.json'
    if path.exists():raise ValueError('baseline_exists_preserve_and_compare')
    rows,volumes=service_rows();settings={};deployments={};running={}
    for role in (*ROLES,'frontend'):
        assert rows[role]['status']=='SUCCESS'
        values=variables(role,rows);private(role+'.env',values)
        settings[role]={'sha256':hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest(),
            'public':{k:values.get(k) for k in SAFE}}
        deployments[role]=railway.api('query($id:String!){deployment(id:$id){id status meta canRedeploy canRollback}}',
            {'id':rows[role]['deployment']})['deployment']
        if role in ROLES:running[role]=runtime(role,rows[role])
    storage=remote(rows['api-gateway']['instance'],'''import os,json,sqlite3
from common.redis_state import RedisState
p=os.environ['ACCOUNT_DB_PATH'];c=sqlite3.connect('file:'+p+'?mode=ro',uri=True)
tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if not r[0].startswith('sqlite_')]
s=RedisState();run=os.environ['AI_RUN_ID']
print(json.dumps({'path':p,'journal':c.execute('pragma journal_mode').fetchone()[0],
 'integrity':c.execute('pragma integrity_check').fetchone()[0],
 'counts':{t:c.execute('select count(*) from '+t).fetchone()[0] for t in tables},
 'redis_ping':s.run(lambda r:r.ping())[0],
 'ledger_keys':{k.decode() if isinstance(k,bytes) else k:str(s.run(lambda r:r.get(k))[0]) for k in s.run(lambda r:r.keys('*'+run+'*'))[0] if 'limit' not in str(k)}}))
c.close()
''')
    with httpx.Client(base_url=CUSTOMER,trust_env=False,timeout=30) as c:
        r=c.get('/');r.raise_for_status()
        assets={u:hashlib.sha256(c.get(u).content).hexdigest() for u in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',r.text)}
    save(path,{'at_kst':now(),'services':rows,'volumes':volumes,'settings':settings,'deployments':deployments,
        'runtime':running,'storage':storage,'assets':assets,'html_sha256':hashlib.sha256(r.content).hexdigest(),
        'frontend_deploy':False,'local_service_changes':False})
    print(json.dumps({'baseline_saved':True,'runtime':running,'storage':storage,'assets':assets}))


if __name__=='__main__':baseline()
