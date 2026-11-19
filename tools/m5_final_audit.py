"""Read-only catalog audit and bounded production M5 smoke; no provider calls."""
import json,hashlib,re,sys,time
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx,numpy as np,redis
import m4_audit_env as env
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.ai_gateway import public_configuration
DEST=ROOT/'evaluation/reports/m5'
def digest(path):
    with path.open('rb') as file:return hashlib.file_digest(file,'sha256').hexdigest()
def main():
    target=DEST/'final_audit.json';assert not target.exists()
    def production_ai():return json.loads(env.docker('exec','pickwear-redis-1','redis-cli','--json','MGET','metrics:ai_calls:A3','metrics:ai_calls:A4','metrics:ai_calls:A5'))
    r=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
    def audit_ai():return [int(r.get('m4-live-20261116:metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')]
    result={'kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'health':{},'production_ai_before':production_ai(),'audit_ai_before':audit_ai()}
    with httpx.Client(timeout=12,trust_env=False) as client:
        for port in (8000,8002,8003):
            response=client.get(f'http://127.0.0.1:{port}/health');response.raise_for_status();result['health'][str(port)]=response.json()
        response=client.post('http://127.0.0.1:8000/api/budget-set',json={'user_id':'m5-production-smoke','budget':200000})
        response.raise_for_status();result['production_outfit']=response.json();assert len(response.json()['sets'])==3
        ids=[i['item_id'] for i in response.json()['sets'][0]]
        response=client.post('http://127.0.0.1:8000/api/outfit/swap',json={'user_id':'m5-production-smoke','budget':200000,'item_ids':ids,'swap_slot':'bottom'})
        response.raise_for_status();result['production_swap']=response.json()
        old=json.loads((DEST/'http_final_off.json').read_text(encoding='utf-8'));ids=[i['item_id'] for i in old['cases']['200000']['body']['sets'][0]]
        samples=[]
        for index in range(55):
            started=time.perf_counter();response=client.post('http://127.0.0.1:8009/api/outfit/swap',json={'user_id':'m5-audit','budget':200000,'item_ids':ids,'swap_slot':'bottom'})
            elapsed=(time.perf_counter()-started)*1000;response.raise_for_status()
            if index>=5:samples.append({'ms':elapsed,'request_id':response.json()['request_id'],'trace':response.json()['trace']})
        values=[s['ms'] for s in samples]
        result['swap_latency']={'n':50,'warmup':5,'p50':float(np.percentile(values,50)),'p95':float(np.percentile(values,95)),'max':max(values),'samples':samples}
    result['production_ai_after']=production_ai();result['audit_ai_after']=audit_ai()
    assert result['production_ai_before']==result['production_ai_after'] and result['audit_ai_before']==result['audit_ai_after']
    baseline=json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))
    result['preserved32']=[{'path':old['path'],'sha256':digest(Path(old['path'])),'match':digest(Path(old['path']))==old['sha256']} for old in baseline['preservation']]
    result['old_m4_reports_preserved']=[{'path':path,'match':digest(ROOT/path)==value} for path,value in baseline['historical_evidence'].items()]
    result['catalog_version']=(ROOT/'data/index/current').read_text().strip()
    assert all(x['match'] for x in result['preserved32']+result['old_m4_reports_preserved'])
    assert all(v['catalog_version']==result['catalog_version'] for v in result['health'].values())
    imports=[];oversized=[]
    for folder in ('common','api_gateway','search_engine','rec_models','tests','tools'):
        for path in (ROOT/folder).rglob('*.py'):
            lines=path.read_text(encoding='utf-8-sig').splitlines()
            if len(lines)>500:oversized.append(str(path.relative_to(ROOT)))
            for n,line in enumerate(lines,1):
                if re.search(r'^\s*(from\s+(google|openai|anthropic)|import\s+(google|openai|anthropic))',line):imports.append({'path':str(path.relative_to(ROOT)),'line':n})
    result.update(sdk_imports=imports,oversized=oversized,configuration=public_configuration())
    details=json.loads(env.docker('inspect','pickwear-redis-1','pickwear-minio-1'))
    result['storage']=[{'name':v['Name'],'id':v['Id'],'started':v['State']['StartedAt'],'volumes':[m.get('Name') for m in v['Mounts']]} for v in details]
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'version':result['catalog_version'],'preserved':len(result['preserved32']),'configuration':result['configuration'],'swap_p95':result['swap_latency']['p95'],'ai_delta_zero':True,'oversized':oversized}))
if __name__=='__main__':main()
