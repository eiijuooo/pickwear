"""Read-only preservation/config checks after deployment; no image-wide scan or re-publication."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common.ai_gateway import configuration
from common.object_store import ObjectStore


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    reports=ROOT/'evaluation/reports';baseline=read(reports/'m4_baseline.json')
    sources=read(reports/'recovery_category_audit.json')['source_preservation']
    preserved=[]
    for old in sources:
        actual=digest(Path(old['path']))
        preserved.append({'path':old['path'],'sha256':actual,'match':actual==old['sha256']})
    artifacts=[{'path':p,'sha256':digest(ROOT/p),'match':digest(ROOT/p)==old} for p,old in baseline['files'].items()]
    version=(ROOT/'data/index/current').read_text().strip()
    manifest=read(ROOT/'data/index'/version/'manifest.json')
    def ai_counters():
        output=subprocess.run(['docker','exec','pickwear-redis-1','redis-cli','--json','MGET',
            'metrics:ai_calls:A3','metrics:ai_calls:A4','metrics:ai_calls:A5'],capture_output=True,text=True,check=True).stdout
        return dict(zip(('A3','A4','A5'),[int(v or 0) for v in json.loads(output)]))
    production_ai_before=ai_counters()
    health={}
    with httpx.Client(timeout=5,trust_env=False) as client:
        for port in (8000,8002,8003):health[str(port)]=client.get(f'http://127.0.0.1:{port}/health').json()
        search=client.post('http://127.0.0.1:8000/api/search',json={'query':'검정 와이드 슬랙스 5만원 이하','top_k':5}).json()
    config=configuration()
    lifecycle=ObjectStore().call('get_bucket_lifecycle_configuration')['Rules']
    imports=[];oversized=[]
    for folder in ('common','api_gateway','search_engine','rec_models','tests','tools'):
        for path in (ROOT/folder).rglob('*.py'):
            lines=path.read_text(encoding='utf-8-sig').splitlines()
            if len(lines)>500:oversized.append(str(path.relative_to(ROOT)))
            for n,line in enumerate(lines,1):
                if re.search(r'^\s*(from\s+(google|openai|anthropic)|import\s+(google|openai|anthropic))',line):
                    imports.append({'path':str(path.relative_to(ROOT)),'line':n,'text':line.strip()})
    inspect=json.loads(subprocess.run(['docker','inspect','pickwear-minio-1','pickwear-redis-1','pickwear-api-gateway-1','pickwear-search-engine-1','pickwear-rec-models-1'],capture_output=True,text=True,encoding='utf-8',check=True).stdout)
    # Never include Config.Env (credentials or secrets could be present).
    containers=[{'name':c['Name'],'id':c['Id'],'started_at':c['State']['StartedAt'],'state':c['State']['Status'],
                 'mounts':[{k:m.get(k) for k in ('Type','Name','Destination','RW')} for m in c['Mounts']]} for c in inspect]
    result={'checked_utc':datetime.now(timezone.utc).isoformat(),'catalog_version':version,'current_unchanged':version==baseline['version'],
        'source20':preserved,'published12':artifacts,'all_preserved':all(x['match'] for x in preserved+artifacts),
        'model_and_version_verified':manifest['embedding_provenance']['model_and_version_verified'],
        'embedding_metadata':manifest['embedding_provenance']['embedding'],
        'model_configuration':{k:config.get(k) for k in ('AI_DISABLED','LLM_PROVIDER','QUERY_EMBEDDING_MODEL','EMBEDDING_DIM','GENERATION_MODEL','AI_DAILY_LIMIT')},
        'api_key_present':bool(config.get('LLM_API_KEY')),'live_ai_verification':'unverified_missing_key' if not config.get('LLM_API_KEY') else 'requires_separate_live_audit',
        'health':health,'production_search':search,'lifecycle_rules':lifecycle,'sdk_imports':imports,'oversized_code_files':oversized,'containers':containers}
    result['production_ai_before']=production_ai_before;result['production_ai_after']=ai_counters()
    result['runtime_no_raw']={}
    for service in ('api-gateway','search-engine','rec-models'):
        output=subprocess.run(['docker','exec','pickwear-'+service+'-1','python','-c',
            "from pathlib import Path; print(not Path('/data/raw').exists())"],capture_output=True,text=True,check=True).stdout
        result['runtime_no_raw'][service]=output.strip()=='True'
    result['versions_match']=all(v['catalog_version']==version for v in health.values())
    result['upload_lifecycle_scoped']=any(r.get('Filter')=={'Prefix':'uploads/'} and r.get('Expiration')=={'Days':7} for r in lifecycle)
    result['sdk_only_gateway']=bool(imports) and all(i['path'].replace('\\','/')=='common/ai_gateway.py' for i in imports)
    (reports/'m4_final_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('catalog_version','all_preserved','versions_match','upload_lifecycle_scoped','sdk_only_gateway','api_key_present','live_ai_verification')},ensure_ascii=False))


if __name__=='__main__':main()
