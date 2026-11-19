"""Read-only production and preservation verification; no image-wide verification."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,sys,re,os
import httpx
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common.ai_gateway import public_configuration,configuration

DEST=ROOT/'evaluation/reports/m4_followup'

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def docker(*args):return subprocess.run(['docker',*args],check=True,capture_output=True,text=True,encoding='utf-8').stdout
def counters():return json.loads(docker('exec','pickwear-redis-1','redis-cli','--json','MGET','metrics:ai_calls:A3','metrics:ai_calls:A4','metrics:ai_calls:A5'))

def main():
    baseline=read(DEST/'baseline.json');version=(ROOT/'data/index/current').read_text().strip()
    manifest=read(ROOT/'data/index'/version/'manifest.json')
    result={'checked_utc':datetime.now(timezone.utc).isoformat(),'catalog_version':version,'config':public_configuration(),
            'ai_before':counters(),'health':{},'search':{},'preservation':[],'historical_evidence':[]}
    with httpx.Client(timeout=10,trust_env=False) as client:
        for port in (8000,8002,8003):
            response=client.get(f'http://127.0.0.1:{port}/health');response.raise_for_status()
            result['health'][str(port)]=response.json()
            assert response.json()['catalog_version']==version
        for target in ('all','men','women'):
            response=client.post('http://127.0.0.1:8000/api/search',json={'query':'셔츠','top_k':12,'target_audience':target})
            response.raise_for_status();result['search'][target]={'body':response.json(),'ms':response.elapsed.total_seconds()*1000}
    result['ai_after']=counters();assert result['ai_before']==result['ai_after']
    for old in baseline['preservation']:
        actual=digest(Path(old['path']));result['preservation'].append({'path':old['path'],'sha256':actual,'match':actual==old['sha256']})
    for path,expected in baseline['historical_evidence'].items():
        result['historical_evidence'].append({'path':path,'match':digest(ROOT/path)==expected})
    result['all_preserved']=all(x['match'] for x in result['preservation']+result['historical_evidence'])
    assert result['all_preserved']
    result['model_and_version_verified']=manifest['embedding_provenance']['model_and_version_verified']
    result['embedding_metadata']=manifest['embedding_provenance']['embedding']
    result['runtime_no_raw']={service:docker('exec','pickwear-'+service+'-1','python','-c',"from pathlib import Path; print(not Path('/data/raw').exists())").strip()=='True' for service in ('api-gateway','search-engine','rec-models')}
    containers=json.loads(docker('inspect',*['pickwear-'+s+'-1' for s in ('api-gateway','search-engine','rec-models','redis','minio')]))
    result['containers']=[{'name':c['Name'],'id':c['Id'],'started_at':c['State']['StartedAt'],'status':c['State']['Status'],
        'mounts':[{k:m.get(k) for k in ('Type','Name','Destination','RW')} for m in c['Mounts']]} for c in containers]
    previous=read(ROOT/'evaluation/reports/m4_final_audit.json')
    result['storage_containers_preserved']=all(any(c['id']==p['id'] for c in result['containers']) for p in previous['containers'] if p['name'] in ('/pickwear-redis-1','/pickwear-minio-1'))
    imports=[];oversized=[];changed=[]
    for folder in ('common','api_gateway','search_engine','rec_models','tests','tools'):
        for path in (ROOT/folder).rglob('*.py'):
            lines=path.read_text(encoding='utf-8-sig').splitlines()
            if len(lines)>500:oversized.append(str(path.relative_to(ROOT)))
            for n,line in enumerate(lines,1):
                if re.search(r'^\s*(from\s+(google|openai|anthropic)|import\s+(google|openai|anthropic))',line):imports.append({'path':str(path.relative_to(ROOT)),'line':n})
            archived=DEST/'baseline_code'/path.relative_to(ROOT)
            if folder in ('common','api_gateway','search_engine','rec_models') and (not archived.exists() or path.read_bytes()!=archived.read_bytes()):changed.append(str(path.relative_to(ROOT)))
    result.update(sdk_imports=imports,oversized=oversized,changed_runtime_files=changed)
    result['sdk_only_gateway']=all(i['path'].replace('\\','/')=='common/ai_gateway.py' for i in imports)
    result['env']={'path':str(ROOT/'.env'),'name':'.env','extension':(ROOT/'.env').suffix,'key_status':result['config']['key_status'],
        'process_key_present':bool(os.getenv('LLM_API_KEY')),'nonsecret_process_overrides':{k:os.getenv(k) for k in ('GENERATION_MODEL','GENERATION_THINKING_LEVEL','AI_DISABLED') if k in os.environ}}
    result['live_ai']={'status':'unverified_empty_key' if result['config']['key_status']!='present' else 'requires_live_verification','A3':'unverified','A4':'unverified','A5':'unverified','provider_calls':0,'not_claimed':'HTTP fallback is not provider success'}
    (DEST/'final_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('catalog_version','config','all_preserved','storage_containers_preserved','sdk_only_gateway','oversized')},ensure_ascii=False))

if __name__=='__main__':main()
