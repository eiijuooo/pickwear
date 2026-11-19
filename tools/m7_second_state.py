"""Preservation and operational counters only; no repeat dashboard acceptance."""
import json,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone
import httpx
from dotenv import dotenv_values
from m7_followup_state import docker,digest,ROOT
DEST=ROOT/'evaluation/reports/m7_followup2'
def main():
    DEST.mkdir(exist_ok=True);label=sys.argv[1];target=DEST/(label+'.json')
    if target.exists():raise RuntimeError('existing evidence')
    old=json.loads((ROOT/'evaluation/reports/m7_followup/before.json').read_text(encoding='utf-8'))
    paths={ROOT/p for p in old['hashes']}|{p for p in (ROOT/'evaluation/reports').rglob('*') if p.is_file() and DEST not in p.parents}
    out={'at':datetime.now(timezone.utc).isoformat(),'hashes':{str(p.relative_to(ROOT)):digest(p) for p in paths},'env_hash':digest(ROOT/'.env'),
         'current':(ROOT/'data/index/current').read_text().strip(),'ct_processes':docker('top','pickwear-ct-pipeline-1')}
    token=dotenv_values(ROOT/'.env')['ADMIN_TOKEN']
    with httpx.Client(timeout=20,trust_env=False) as c:
        out['stats']=c.get('http://127.0.0.1:8000/api/admin/stats',headers={'X-Admin-Token':token}).json()
        out['health']={s:c.get(f'http://127.0.0.1:{p}/health').json() for s,p in [('gateway',8000),('search',8002),('rec',8003)]}
    out['containers']={}
    for name in ('api-gateway','search-engine','rec-models','dashboard','ct-pipeline','simulator','redis','minio'):
        r=json.loads(docker('inspect','pickwear-'+name+'-1'))[0]
        out['containers'][name]={'id':r['Id'],'image':r['Image'],'started_at':r['State']['StartedAt'],'nano_cpus':r['HostConfig']['NanoCpus'],'memory':r['HostConfig']['Memory']}
    with target.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
    print(json.dumps({'label':label,'current':out['current'],'ai_calls':out['stats']['ai_calls']}))
if __name__=='__main__':main()
