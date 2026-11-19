"""Read-only M8 release evidence; refuses to replace an earlier result."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,re,subprocess,sys
import httpx
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m8'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    label=sys.argv[1] if len(sys.argv)>1 else 'final'
    if not re.fullmatch(r'[a-z0-9_]+',label):raise ValueError('invalid label')
    target=DEST/(label+'_verification.json')
    if target.exists():raise RuntimeError('Existing evidence')
    before=json.loads((DEST/'before.json').read_text(encoding='utf-8'))
    settings=dotenv_values(ROOT/'.env')
    with httpx.Client(base_url='http://127.0.0.1:3000',timeout=15,trust_env=False) as c:
        page=c.get('/');health=c.get('/health').json();assert page.status_code==200
        matches={}
        for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"',page.text):
            response=c.get(asset);matches[asset]=response.status_code==200 and response.content==(ROOT/'frontend/dist'/asset.lstrip('/')).read_bytes()
        bad=c.get('/api/not-valid');assert bad.status_code==404 and 'application/json' in bad.headers['content-type']
        stats=c.get('/api/admin/stats',headers={'X-Admin-Token':settings['ADMIN_TOKEN']}).json()
    changed=[p for p,h in before['hashes'].items() if digest(ROOT/p)!=h]
    delta={k:stats['ai_calls'][k]-v for k,v in before['stats']['ai_calls'].items()}
    secrets=[v for k,v in settings.items() if any(t in k for t in ('KEY','TOKEN','PASSWORD','SECRET')) and v and len(v)>5]
    secret_matches=[str(p.relative_to(ROOT)) for p in (ROOT/'frontend/dist').rglob('*') if p.is_file() and any(v.encode() in p.read_bytes() for v in secrets)]
    processes=[json.loads(r) for r in subprocess.check_output(['docker','compose','ps','--format','json'],cwd=ROOT,text=True,encoding='utf-8').splitlines()]
    versions={};containers={}
    for name in ['api-gateway','search-engine','rec-models','dashboard','ct-pipeline','simulator','redis','minio','frontend']:
        row=json.loads(subprocess.check_output(['docker','inspect','pickwear-'+name+'-1'],text=True,encoding='utf-8'))[0]
        containers[name]={'id':row['Id'],'image':row['Image'],'started_at':row['State']['StartedAt'],'state':row['State']['Status']}
    with httpx.Client(timeout=15,trust_env=False) as c:
        for name,port in [('search',8002),('rec',8003)]:versions[name]=c.get(f'http://127.0.0.1:{port}/health').json()['catalog_version']
    result={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'customer_url':'http://127.0.0.1:3000','health':health,'internal_versions':versions,
        'provider_diff':delta,'changed_preserved_files':changed,'env_unchanged':digest(ROOT/'.env')==before['env_hash'],'secret_matches':secret_matches,
        'static_matches':matches,'api_error_status':bad.status_code,'containers':containers,'running_services':[r['Service'] for r in processes if r['State']=='running'],
        'frontend_line_counts':{str(p.relative_to(ROOT)):len(p.read_text(encoding='utf-8').splitlines()) for p in (ROOT/'frontend/src').glob('*') if p.is_file()}}
    assert health['ai_configuration']['ai_disabled'] and not any(delta.values()) and not changed and not secret_matches and all(matches.values())
    assert max(result['frontend_line_counts'].values())<=500
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'at_kst':result['at_kst'],'calls':delta,'preserved':not changed,'services':len(result['running_services'])}))
if __name__=='__main__':main()
