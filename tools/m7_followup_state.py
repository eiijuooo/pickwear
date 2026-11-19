"""Read-only evidence collection. Never serialize credentials or full Docker env."""
import hashlib,json,subprocess,sys,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m7_followup'
NAMES=('dashboard','api-gateway','search-engine','rec-models','ct-pipeline','simulator','redis','minio')
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def docker(*args):return subprocess.check_output(['docker',*args],text=True,encoding='utf-8')
def main():
    label=sys.argv[1];DEST.mkdir(exist_ok=True);target=DEST/(label+'.json')
    if target.exists():raise RuntimeError('evidence exists')
    env=dotenv_values(ROOT/'.env');token=env.get('ADMIN_TOKEN');data={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat()}
    baseline=json.loads((ROOT/'evaluation/reports/m7/baseline.json').read_text(encoding='utf-8'))
    files=[ROOT/p for p in baseline['preservation']]
    files+= [p for p in (ROOT/'evaluation/reports').rglob('*') if p.is_file() and DEST not in p.parents]
    data['hashes']={str(p.relative_to(ROOT)):digest(p) for p in set(files) if p.is_file()}
    data['env_hash']=digest(ROOT/'.env');data['current']=(ROOT/'data/index/current').read_text().strip()
    data['token_projection_match']=all(dotenv_values(ROOT/f'data/runtime/{role}/.env').get('ADMIN_TOKEN')==token for role in ('dashboard','ct'))
    data['containers']={}
    for name in NAMES:
        info=json.loads(docker('inspect','pickwear-'+name+'-1'))[0]
        safe={k:v for k,v in (r.split('=',1) for r in info['Config']['Env']) if k in ('AI_DISABLED','API_GATEWAY_URL','SETTINGS_FILE','PYTHONPATH','CT_RUN_EVAL','CT_INTERVAL_SEC')}
        data['containers'][name]={'id':info['Id'],'image':info['Image'],'started':info['State']['StartedAt'],'restarts':info['RestartCount'],'command':info['Config']['Cmd'],'ports':info['NetworkSettings']['Ports'],'settings':safe,'nano_cpus':info['HostConfig']['NanoCpus'],'memory_limit':info['HostConfig']['Memory'],'mounts':[{'destination':r['Destination'],'rw':r['RW']} for r in info['Mounts']]}
    data['docker_stats']=docker('stats','--no-stream','--format','{{json .}}').splitlines()
    data['ct_processes']=docker('top','pickwear-ct-pipeline-1')
    data['dashboard_http']={}
    with httpx.Client(timeout=10,trust_env=False) as c:
        for host in ('127.0.0.1','localhost','[::1]'):
            for path in ('/','/_stcore/health'):
                try:
                    r=c.get(f'http://{host}:8501{path}');out={'status':r.status_code,'redirect':r.is_redirect,'bytes':len(r.content)}
                except httpx.HTTPError as e:out={'error':type(e).__name__}
                data['dashboard_http'][host+path]=out
        data['health']={name:c.get(f'http://127.0.0.1:{port}/health').json() for name,port in [('gateway',8000),('search',8002),('rec',8003)]}
        data['stats']=c.get('http://127.0.0.1:8000/api/admin/stats',headers={'X-Admin-Token':token}).json()
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'label':label,'current':data['current'],'dashboard_http':data['dashboard_http'],'token_projection_match':data['token_projection_match'],'ai_calls':data['stats'].get('ai_calls')}))
if __name__=='__main__':main()
