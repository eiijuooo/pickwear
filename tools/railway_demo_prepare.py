"""Bounded demo verification settings and read-only evidence. Never resets ledgers."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
from railway_control import api, cli, inventory, PROJECT, ENVIRONMENT, WORKSPACE

OUT = ROOT / 'tmp/railway-20261123/demo-final'
OUT.mkdir(parents=True, exist_ok=True)
QUERY = '카키 바지 주말 산책'
DESCRIPTION = '고요하면서 정돈된 인상을 전하고 싶어요'


def remote(instance, code):
    result = subprocess.run(['ssh', '-T', '-o', 'BatchMode=yes', '-o',
        'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=12', '-i',
        str(Path.home() / '.ssh/id_ed25519'), instance + '@ssh.railway.com',
        shlex.join(['python', '-c', code])], capture_output=True, text=True,
        encoding='utf-8', timeout=45)
    if result.returncode:
        raise RuntimeError('read-only Railway SSH failed, output withheld')
    return json.loads(result.stdout)


def service_rows():
    data = inventory()
    env = next(e['node'] for e in data['environments']['edges'] if e['node']['id'] == ENVIRONMENT)
    rows = {}
    for edge in env['serviceInstances']['edges']:
        row = edge['node']; dep = row['latestDeployment']
        rows[row['serviceName']] = dict(service=row['serviceId'], instance=row['id'],
            deployment=dep['id'], status=dep['status'], image=dep.get('meta', {}).get('imageDigest'),
            created_at=dep['createdAt'], domains=row['domains'])
    volumes = [{k: e['node'][k] for k in ('id', 'serviceId', 'mountPath', 'state')}
               for e in env['volumeInstances']['edges']]
    return rows, volumes


STATS = '''
import json,urllib.request
from dotenv import dotenv_values
cfg=dotenv_values('/app/.env',interpolate=False)
req=urllib.request.Request('http://127.0.0.1:8000/api/admin/stats',headers={'X-Admin-Token':cfg['ADMIN_TOKEN']})
with urllib.request.urlopen(req,timeout=10) as response: body=json.load(response)
print(json.dumps({k:body.get(k) for k in ('ai_modes','ai_usage','ai_calls','ai_cache_hits','catalog_version','observed_at')}))
'''

CACHE_PROBE = r'''
import hashlib,json,time
from pathlib import Path
from common import ai_gateway as ai
from common.ai_policy import AIPolicy,request_policy
from common.redis_state import RedisState
from search_engine.query_parser import parse_details
from api_gateway.onboarding import analyze
from unittest.mock import patch
query='카키 바지 주말 산책';description='고요하면서 정돈된 인상을 전하고 싶어요'
state=RedisState();config=ai.configuration();found=[]
class Stopped(RuntimeError):pass
class Capture:
 def get(self,key):
  value=state.get(key)
  ttl=state.run(lambda p:p.ttl(state.key(key)))[0]
  found.append({'key':key,'present':value is not None,'ttl_seconds':ttl,
    'dimension':len(value) if isinstance(value,list) else None})
  raise Stopped()
gateway=ai.Gateway(Capture(),{**config,'AI_DISABLED':'0','LLM_API_KEY':'offline-probe-only'},
 provider=lambda *a:(_ for _ in ()).throw(AssertionError('provider forbidden')))
parsed,_=parse_details(query);prompts=Path('/app/common/prompts')
with request_policy(AIPolicy('read-only-demo-preflight',frozenset(['A3','A4']),time.time()+10,0)):
 try:gateway.embed_text(query)
 except Stopped:pass
 prompt=(prompts/'search_parse.txt').read_text()+chr(10)+json.dumps({'residual':parsed['residual']},ensure_ascii=False)
 try:gateway.complete_json(prompt,json.loads((prompts/'search_parse.schema.json').read_text()))
 except Stopped:pass
 registry=json.loads(Path('/app/persona/persona_registry.json').read_text())
 with patch.object(ai,'complete_json',gateway.complete_json):
  try:analyze({'description':description},registry)
  except Stopped:pass
parts=[config['QUERY_EMBEDDING_MODEL'],ai.DIMENSION,ai.INPUT_PROTOCOL,'embed_image',
 'f12c840a4ab042e01cc9c8a140ab619fc2cf117dd5f51671497400c906485770',None]
photo_key='cache:query_embedding:'+hashlib.sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()
try:Capture().get(photo_key)
except Stopped:pass
assert len(found)==4
print(json.dumps({'configuration':ai.public_configuration(),'query':query,'description':description,
 'rules':parsed,'cache':dict(zip(['text_embedding','search_a4','onboarding_a4','photo_embedding'],found))}))
'''


def save(name, value):
    with (OUT / (name + '.json')).open('x', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def observe(name):
    from concurrent.futures import ThreadPoolExecutor
    rows, volumes = service_rows()
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(remote, rows['api-gateway']['instance'], STATS)
        b = pool.submit(remote, rows['search-engine']['instance'], CACHE_PROBE)
        ledger, caches = a.result(), b.result()
    result = {'at': datetime.now(timezone.utc).isoformat(), 'services': rows,
              'volumes': volumes, 'ledger': ledger, 'caches': caches}
    save(name, result)
    print(json.dumps({'evidence': str(OUT / (name + '.json')), 'ledger': ledger,
                      'caches': caches, 'services': {k:v['status'] for k,v in rows.items()}}, ensure_ascii=True))


def authorize():
    before = json.loads((OUT / 'before.json').read_text(encoding='utf-8'))
    usage = before['ledger']['ai_usage']; counters = usage['observed_keys']
    assert usage['run_id'] == 'railway-demo-20261123'
    embedding = counters['ai:run:railway-demo-20261123:embedding'] or 0
    generation = counters['ai:run:railway-demo-20261123:generation'] or 0
    assert embedding == 2 and generation == 0, 'baseline changed: inspect before authorization'
    assert before['caches']['cache']['photo_embedding']['present'], 'photo cache required'
    assert usage['daily_remaining_by_reservation_policy'] >= 5
    limits = {'AI_RUN_EMBEDDING_LIMIT': str(embedding+1), 'AI_RUN_GENERATION_LIMIT': str(generation+4)}
    save('authorization', {'additional_embedding': 1, 'additional_generation': 4,
                          'baseline_embedding': embedding, 'baseline_generation': generation,
                          'limits': limits, 'run_id': usage['run_id']})
    for role in ('search-engine','api-gateway'):
        api('mutation($input:VariableCollectionUpsertInput!){variableCollectionUpsert(input:$input)}',
            {'input': {'projectId':PROJECT,'environmentId':ENVIRONMENT,
             'serviceId':before['services'][role]['service'],'variables':limits,
             'replace':False,'skipDeploys':True}})
    save('limits-staged', limits)
    print(json.dumps(limits))


def export_cached_inputs():
    """Read existing successful vectors and this test user's pool, never call AI."""
    previous=json.loads((OUT/'after-text.json').read_text(encoding='utf-8'))
    keys={name:previous['caches']['cache'][name]['key'] for name in ('text_embedding','photo_embedding')}
    rows,_=service_rows()
    script='''
import json
from common.redis_state import RedisState
from api_gateway.features import Features
state=RedisState()
keys=KEYS
user='railway-final-demo-20261123-bounded'
print(json.dumps({'vectors':{k:state.get(v) for k,v in keys.items()},
 'features':Features(state).read(user),'outfit_pool':state.get('cache:outfit_pool:'+user)}))
'''.replace('KEYS',repr(keys))
    result=remote(rows['api-gateway']['instance'],script)
    assert all(isinstance(v,list) and len(v)==768 for v in result['vectors'].values())
    save('cached-inputs',result)
    print(json.dumps({'cached_vectors':list(result['vectors']),
        'outfit_pool_present':result['outfit_pool'] is not None,'new_provider_calls':0}))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action', choices=('observe','authorize','usage','export-cached-inputs'))
    parser.add_argument('label',nargs='?');args=parser.parse_args()
    if args.action=='observe':observe(args.label)
    elif args.action=='authorize':authorize()
    elif args.action=='export-cached-inputs':export_cached_inputs()
    elif args.action=='usage':
        body=json.loads(cli(['usage','projects','--workspace',WORKSPACE,'--json']))
        body['projects']=[p for p in body['projects'] if p['id']==PROJECT]
        save(args.label or 'usage',body);print(json.dumps(body))
