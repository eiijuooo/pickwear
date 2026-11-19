"""Read-only M9 restart/preservation evidence, never prints container environments."""
import hashlib,json,re,subprocess,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m9'
ROLES=('api-gateway','search-engine','rec-models','dashboard','ct-pipeline','simulator','redis','minio','frontend')

def docker(*args):
    return subprocess.check_output(['docker',*args],cwd=ROOT,text=True,encoding='utf-8').strip()

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    label=sys.argv[1];target=DEST/(label+'.json')
    if target.exists():raise RuntimeError('evidence already exists')
    baseline=json.loads((DEST/'before.json').read_text(encoding='utf-8'))
    settings=dotenv_values(ROOT/'.env')
    summaries=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'evaluation/reports').glob('m9-smoke-*/summary.json')]
    users=[r['flow']['user_id'] for r in summaries if r['status']=='passed']
    result={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
            'docker_context':docker('context','show'),'project':'pickwear',
            'current':(ROOT/'data/index/current').read_text().strip(),
            'env_unchanged':digest(ROOT/'.env')==baseline['env_hash'],
            'changed_preserved_files':[p for p,h in baseline['hashes'].items() if digest(ROOT/p)!=h],
            'raw_count':sum(p.replace('\\','/').startswith('data/raw/') for p in baseline['hashes']),
            'published_count':sum(p.replace('\\','/').startswith('data/index/') for p in baseline['hashes'])}
    containers={}
    for role in ROLES:
        row=json.loads(docker('inspect','pickwear-'+role+'-1'))[0]
        containers[role]={'id':row['Id'],'image':row['Image'],'started_at':row['State']['StartedAt'],
            'status':row['State']['Status'],'health':row['State'].get('Health',{}).get('Status'),
            'project':row['Config']['Labels']['com.docker.compose.project'],
            'mounts':[{k:m.get(k) for k in ('Type','Name','Destination','RW')} for m in row['Mounts']]}
    result['containers']=containers
    result['volumes']={v:json.loads(docker('volume','inspect','pickwear_'+v))[0]['CreatedAt'] for v in ('redis_data','minio_data')}
    result['simulator']=json.loads(docker('compose','exec','-T','simulator','python','-m','simulator.main','status'))
    with httpx.Client(timeout=20,trust_env=False) as client:
        result['health']={s:client.get(f'http://127.0.0.1:{p}/health').json() for s,p in [('gateway',8000),('search',8002),('rec',8003)]}
        result['features']={u:client.get(f'http://127.0.0.1:8000/api/features/{u}').json()['features'] for u in users}
        headers={'X-Admin-Token':settings['ADMIN_TOKEN']}
        stats=client.get('http://127.0.0.1:8000/api/admin/stats',headers=headers)
        assert stats.status_code==200
        result['stats']=stats.json()
        result['ct']=client.get('http://127.0.0.1:8000/api/admin/ct',headers=headers).json()
        result['auth_statuses']=[client.get('http://127.0.0.1:8000/api/admin/stats',headers=h).status_code for h in ({},{'X-Admin-Token':'invalid-m9-test'},headers)]
        page=client.get('http://127.0.0.1:3000/')
        result['frontend_status']=page.status_code
        result['static_matches']={asset:(ROOT/'frontend/dist'/asset.lstrip('/')).exists() and client.get('http://127.0.0.1:3000'+asset).content==(ROOT/'frontend/dist'/asset.lstrip('/')).read_bytes()
                                  for asset in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',page.text)}
        result['dashboard_health']=client.get('http://127.0.0.1:8501/_stcore/health').status_code
    result['provider_delta']={p:n-baseline['stats']['ai_calls'][p] for p,n in result['stats']['ai_calls'].items()}
    # Compare only token equality inside each role, never output its value.
    result['operator_admin_access']={role:docker('compose','exec','-T',role,'python','-c',
        "from common.operator_client import OperatorClient; c=OperatorClient(); print(c.call('/api/admin/stats')['status']); c.close()") for role in ('dashboard','ct-pipeline')}
    secrets=[v.encode() for k,v in settings.items() if v and len(v)>5 and any(t in k for t in ('KEY','TOKEN','SECRET','PASSWORD'))]
    result['bundle_secret_matches']=[p.name for p in (ROOT/'frontend/dist').rglob('*') if p.is_file() and any(v in p.read_bytes() for v in secrets)]
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:result[k] for k in ('at_kst','current','env_unchanged','raw_count','published_count','provider_delta','auth_statuses')},ensure_ascii=False))

if __name__=='__main__':main()
