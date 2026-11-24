"""Targeted V1 guidance release evidence. Never changes variables or data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from railway_control import api, cli, inventory, PROJECT, ENVIRONMENT
from railway_demo_prepare import remote, service_rows, STATS
from railway_demo_readiness import http_checks, photo_cache

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/railway-guidance-release-20261124'
ROLES = ('search-engine', 'api-gateway', 'frontend')
SAFE_VARIABLES = ('APP_ROLE','PORT','DATA_DIR','EVAL_REPORTS_DIR','AI_DISABLED','AI_RUN_ID',
    'AI_DAILY_LIMIT','AI_RUN_GENERATION_LIMIT','AI_RUN_EMBEDDING_LIMIT','GENERATION_MODEL',
    'GENERATION_THINKING_LEVEL','QUERY_EMBEDDING_MODEL','EMBEDDING_DIM','BOOTSTRAP_ONLY',
    'CT_RUN_EVAL','GATEWAY_HOST','GATEWAY_PORT','SEARCH_ENGINE_URL','REC_MODELS_URL')


def save(name, value):
    OUT.mkdir(exist_ok=True)
    with (OUT / (name + '.json')).open('x', encoding='utf-8') as file:
        json.dump(value, file, ensure_ascii=False, indent=2)


def settings(service):
    values = json.loads(cli(['variables','--service',service,'--environment',ENVIRONMENT,'--json']))
    return {'values':{k:values[k] for k in SAFE_VARIABLES if k in values},
        'names':sorted(values), 'secret_present':{k:bool(values.get(k)) for k in
            ('LLM_API_KEY','SITE_PASSWORD','ADMIN_TOKEN','REDIS_URL')},
        'all_values_sha256':hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()}


CODE_PROBE = '''
import hashlib,json,os
from pathlib import Path
roots=('api_gateway','search_engine','common','rec_models','persona','infra/railway')
files={str(p.relative_to('/app')):hashlib.sha256(p.read_bytes()).hexdigest()
 for r in roots for p in (Path('/app')/r).rglob('*')
 if p.is_file() and p.suffix in ('.py','.json','.txt') and '__pycache__' not in str(p)}
print(json.dumps({'files':files,'current':Path(os.environ['DATA_DIR'],'index/current').read_text().strip()}))
'''


def observe(label):
    rows, volumes = service_rows()
    data = inventory()
    env = next(e['node'] for e in data['environments']['edges'] if e['node']['id']==ENVIRONMENT)
    config = {e['node']['serviceName']:{k:v for k,v in e['node'].items() if k in
        ('healthcheckPath','healthcheckTimeout','source','rootDirectory','startCommand','buildCommand',
         'restartPolicyType','restartPolicyMaxRetries','sleepApplication','numReplicas','region','domains')}
        for e in env['serviceInstances']['edges']}
    result={'at':datetime.now(timezone.utc).isoformat(),'project':PROJECT,'environment':ENVIRONMENT,
        'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),
        'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'services':rows,'volumes':volumes,'service_settings':config}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={role:pool.submit(settings,rows[role]['service']) for role in ROLES}
        result['variables']={role:f.result() for role,f in futures.items()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={'ledger':pool.submit(remote,rows['api-gateway']['instance'],STATS),
            'photo_cache':pool.submit(photo_cache,rows['search-engine']['instance']),
            'http':pool.submit(http_checks)}
        result.update({key:f.result() for key,f in futures.items()})
    for role in ('api-gateway','search-engine'):
        result.setdefault('runtime_code',{})[role]=remote(rows[role]['instance'],CODE_PROBE)
    save(label,result)
    print(json.dumps({'file':str(OUT/(label+'.json')),'services':{k:v['status'] for k,v in rows.items()},
        'ledger':result['ledger'],'photo_cache':result['photo_cache'],'http_pass':result['http']['pass']},ensure_ascii=False))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['observe']);parser.add_argument('label')
    args=parser.parse_args();observe(args.label)
