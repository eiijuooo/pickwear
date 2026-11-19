"""Bounded recovery probes against the explicitly isolated rehearsal only."""
import argparse,hashlib,json,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]
TEST=ROOT/'data/runtime/m10/rehearsal-v11-20261120'
OUT=ROOT/'evaluation/reports/v1_autorecovery_20261120'
PROJECT='pw-v1-parallel-rehearsal-20261120'
NAME=PROJECT+'-api-gateway-1'
FRONT=PROJECT+'-frontend-1'
NETWORK=PROJECT+'_default'
POLL_SECONDS=.5
OBSERVE_SECONDS=12
BASE=['docker','compose','--env-file',str(TEST/'.env'),'-f',str(TEST/'rehearsal.compose.json'),'-p',PROJECT]

def run(*args):return subprocess.check_output(list(args),text=True,encoding='utf-8').strip()
def inspect(name):return json.loads(run('docker','inspect',name))[0]
def snapshot():
    d=inspect(NAME);f=inspect(FRONT)
    return {'id':d['Id'],'ip':d['NetworkSettings']['Networks'][NETWORK]['IPAddress'],'started':d['State']['StartedAt'],
            'health':d['State']['Health'],'frontend_started':f['State']['StartedAt'],
            'dns':run('docker','exec',FRONT,'getent','hosts','api-gateway')}
def stamp():return datetime.now(timezone.utc).isoformat()
def check_isolation():
    for role in ('api-gateway','search-engine','rec-models','minio','redis','frontend'):
        d=inspect(PROJECT+'-'+role+'-1')
        assert d['Config']['Labels']['com.docker.compose.project']==PROJECT
        env=dict(e.split('=',1) for e in d['Config']['Env'] if '=' in e)
        if role in ('api-gateway','search-engine'):assert env['AI_DISABLED']=='1'
        assert not any(env.get(k) for k in ('LLM_API_KEY','GEMINI_API_KEY','GOOGLE_API_KEY'))
        for m in d['Mounts']:
            if m['Type']=='volume':assert m['Name'].startswith(PROJECT+'_')
            elif m['Type']=='bind':assert 'rehearsal-v11-20261120' in m['Source']

def request(client,path,method='GET',data=None):
    start=time.monotonic();entry={'at':stamp(),'method':method,'path':path}
    try:
        r=client.request(method,path,json=data);entry.update(status=r.status_code,elapsed_ms=(time.monotonic()-start)*1000)
        if 'application/json' in r.headers.get('content-type',''):
            body=r.json();entry.update(request_id=body.get('request_id'),catalog_version=body.get('catalog_version'),ai=body.get('ai'))
        else:entry['sha256']=hashlib.sha256(r.content).hexdigest()
    except httpx.HTTPError as e:entry.update(status=None,error=type(e).__name__)
    return entry

def main(label,action,ip):
    check_isolation();before=snapshot();start=time.monotonic()
    command=None
    if action=='restart':command=['docker','restart',NAME]
    if action=='recreate':
        network=json.loads(run('docker','network','inspect',NETWORK))[0]
        assert ip and ip not in [v['IPv4Address'].split('/')[0] for v in network['Containers'].values()]
        override=OUT/(label+'-ip.compose.json')
        override.write_text(json.dumps({'services':{'api-gateway':{'networks':{'default':{'ipv4_address':ip}}}}}),encoding='utf-8')
        command=BASE[:-2]+['-f',str(override),'-p',PROJECT,'up','-d','--no-deps','--force-recreate','api-gateway']
    process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8') if command else None
    client=httpx.Client(base_url='http://127.0.0.1:19300',trust_env=False,timeout=2)
    timeline=[];healthy_at=None;observed_new=False
    while time.monotonic()-start<100:
        try:
            d=inspect(NAME);changed=d['Id']!=before['id'] if action=='recreate' else d['State']['StartedAt']!=before['started']
            observed_new=observed_new or changed or action=='observe'
            health=d['State'].get('Health',{}).get('Status')
        except subprocess.CalledProcessError:health='absent'
        elapsed=time.monotonic()-start
        if observed_new and health=='healthy' and healthy_at is None:healthy_at=elapsed
        e=request(client,'/health');e.update(elapsed_seconds=elapsed,backend_health=health);timeline.append(e)
        if healthy_at is not None and elapsed-healthy_at>=OBSERVE_SECONDS:break
        time.sleep(POLL_SECONDS)
    if process:
        output,_=process.communicate(timeout=30);(OUT/(label+'-command.log')).write_text(output,encoding='utf-8')
        assert process.returncode==0
    after=snapshot();assert after['frontend_started']==before['frontend_started']
    if action=='recreate':assert before['ip']!=after['ip'] and after['ip']==ip
    smoke=json.loads((TEST/'smoke.json').read_text(encoding='utf-8'));anchor=smoke['anchor']
    checks=[request(client,'/api/personas'),request(client,'/api/search','POST',{'query':'검정 슬랙스','top_k':3}),
            request(client,'/api/images/'+anchor+'?size=original'),request(client,'/api/images/'+anchor+'?size=thumb'),
            request(client,'/api/onboarding/select','POST',{'user_id':'autorecovery-isolated','persona_scores':smoke['features']['persona_scores']})]
    image_hashes={r['size']:r['sha256'] for r in smoke['images']}
    for check in checks:
        if check['status']==200 and '?size=' in check['path']:assert check['sha256']==image_hashes[check['path'].split('=')[-1]]
    good=[e for e in timeline if healthy_at is not None and e['elapsed_seconds']>=healthy_at and e['status']==200]
    result={'label':label,'action':action,'before':before,'after':after,'healthy_observed_seconds':healthy_at,
            'first_success_after_healthy_seconds':None if not good else good[0]['elapsed_seconds']-healthy_at,
            'all_final_paths_ok':all(e['status']==200 for e in checks),'timeline':timeline,'checks':checks,
            'no_frontend_restart_or_reload':True}
    (OUT/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('before','after','timeline','checks')},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('label');p.add_argument('action',choices=['restart','recreate','observe']);p.add_argument('--ip');a=p.parse_args();main(a.label,a.action,a.ip)
