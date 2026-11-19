"""No further live AI calls: OFF checks, current configuration and file preservation."""
import json,hashlib,sys,time,os
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx,redis
import m4_audit_env as env
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.ai_gateway import public_configuration
DEST=ROOT/'evaluation/reports/m4_live_20261116'
PREFIX='m4-live-20261116:'

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    target=DEST/'final.json'
    if target.exists():raise RuntimeError('preserve_existing_report')
    r=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
    def counts():return {p:int(r.get(PREFIX+'metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
    def prod_counts():return json.loads(env.docker('exec','pickwear-redis-1','redis-cli','--json','MGET','metrics:ai_calls:A3','metrics:ai_calls:A4','metrics:ai_calls:A5'))
    result={'kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'live_before':counts(),'production_before':prod_counts(),'health':{}}
    env.PREFIX='m4-live-'
    env.launch('off','pickwear-api-gateway',['python','-m','uvicorn','api_gateway.app:app','--host','0.0.0.0','--port','8000'],
        '127.0.0.1:8007:8000',{'AI_DISABLED':'1','AI_DAILY_LIMIT':'6','REDIS_KEY_PREFIX':PREFIX,
            'SEARCH_ENGINE_URL':'http://m4-live-search:8002','REC_MODELS_URL':'http://rec-models:8003'})
    result['off_health']=env.ready('http://127.0.0.1:8007/health')
    item=json.loads((DEST/'requests.json').read_text(encoding='utf-8'))['image']['item_id']
    with httpx.Client(timeout=10,trust_env=False) as client:
        result['off_requests']=[]
        for path,payload in [('/api/search',{'query':'차분하고 단정한 분위기의 셔츠','top_k':3}),('/api/explain-results',{'user_id':'m4-live-off','item_ids':[item],'context':'색상과 형태 설명'})]:
            start=time.perf_counter();response=client.post('http://127.0.0.1:8007'+path,json=payload)
            result['off_requests'].append({'path':path,'status':response.status_code,'ms':(time.perf_counter()-start)*1000,'body':response.json()})
        for port in (8000,8002,8003):
            response=client.get(f'http://127.0.0.1:{port}/health');response.raise_for_status();result['health'][str(port)]=response.json()
    result['live_after']=counts();result['production_after']=prod_counts()
    assert result['live_before']==result['live_after'] and result['production_before']==result['production_after']
    result['runtime_settings']={}
    for service in ('pickwear-api-gateway-1','pickwear-search-engine-1'):
        safe=env.docker('exec',service,'python','-c',"import json; from common.ai_gateway import public_configuration; print(json.dumps(public_configuration()))")
        details=json.loads(env.docker('inspect',service))[0]
        allowed=('AI_DISABLED','GENERATION_MODEL','GENERATION_THINKING_LEVEL','QUERY_EMBEDDING_MODEL','EMBEDDING_DIM')
        result['runtime_settings'][service]={'fresh_process':json.loads(safe),'container_overrides':{s.split('=',1)[0]:s.split('=',1)[1] for s in details['Config']['Env'] if s.split('=',1)[0] in allowed},
            'env_mount':[{'source':m['Source'],'destination':m['Destination'],'rw':m['RW']} for m in details['Mounts'] if m['Destination']=='/app/.env']}
    previous=json.loads((ROOT/'evaluation/reports/m4_followup/final_audit.json').read_text(encoding='utf-8'))
    result['preservation']=[{'path':x['path'],'match':digest(Path(x['path']))==x['sha256']} for x in previous['preservation']]
    result['historical_preserved']=[{'path':x['path'],'match':digest(ROOT/x['path'])==json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))['historical_evidence'][x['path']]} for x in previous['historical_evidence']]
    version=(ROOT/'data/index/current').read_text().strip();result['catalog_version']=version
    manifest=json.loads((ROOT/'data/index'/version/'manifest.json').read_text(encoding='utf-8'))
    result['embedding_provenance']=manifest['embedding_provenance']
    result['root_config']=public_configuration()
    assert result['root_config']['key_status']=='present'
    assert all(v['match'] for v in result['preservation']+result['historical_preserved'])
    assert all(v['catalog_version']==version for v in result['health'].values())
    assert all(result['health'][p]['ai_configuration']['ai_disabled'] for p in ('8000','8002'))
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'live_total':sum(result['live_after'].values()),'off_delta_zero':True,'preserved':len(result['preservation']),
        'key_status':result['root_config']['key_status'],'production_ai_disabled':True,'version':version}))

if __name__=='__main__':main()
