"""Read existing Railway runtime evidence only; no deploy, AI call or data writes."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

from common.ai_gateway import image_input

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/price-label-review-20261208'
KEY = Path.home() / '.ssh/pickwear_railway_ed25519'
ROLES = ('rec-models', 'search-engine', 'api-gateway')
REFERENCES = (
    ('jiwon', 'jiwon_reference_slacks.png',
     '이 사진처럼 통이 넉넉하고 일자로 떨어지는 검정 바지를 찾고 있어요. 6만 원 이하로 보고 싶어요.'),
    ('taehyun', 'taehyun_reference_khaki_cargo.png',
     '이 사진처럼 통이 넉넉하고 옆에 큰 주머니가 있는 바지를 찾고 있어요. 색은 검정으로, 6만 원 이하였으면 좋겠어요.'),
)
REMOTE = r"""
import hashlib,json,os,sqlite3
from collections import Counter
from datetime import datetime,timezone,timedelta
from pathlib import Path
from common import ai_gateway as ai
from common.redis_state import RedisState
from search_engine.query_parser import parse_details
from search_engine.intent import request_contract
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
 return h.hexdigest()
data=Path(os.environ['DATA_DIR']);version=(data/'index/current').read_text().strip()
folder=data/'index'/version
manifest=json.loads((folder/'manifest.json').read_text())
lp=Path(os.environ.get('STYLE_LABEL_PATH','/nonexistent'))
labels=json.loads(lp.read_text()) if lp.is_file() else {}
state=RedisState();cfg=ai.configuration();instant=datetime.now(timezone.utc)
used={kind:int(state.get('ai:run:'+cfg['AI_RUN_ID']+':'+kind) or 0) for kind in ('embedding','generation')}
daily=int(state.get('ai:daily:'+instant.strftime('%Y%m%d')) or 0)
prefix=(ai.PROMPTS/'embedding_text.txt').read_text().strip()
def probe(kind,hashed,schema=None):
 model=cfg['QUERY_EMBEDDING_MODEL'] if kind.startswith('embed') else cfg['GENERATION_MODEL']
 parts=[model,ai.DIMENSION,ai.INPUT_PROTOCOL,kind,hashed,schema]
 if not kind.startswith('embed'):
  parts+=['generation-v2',cfg.get('AI_DISABLED','1'),cfg.get('GENERATION_THINKING_LEVEL',ai.THINKING_LEVEL)]
  if cfg.get('GENERATION_API_VERSION'):parts.append({'api_version':cfg['GENERATION_API_VERSION']})
 key=('cache:query_embedding:' if kind.startswith('embed') else 'cache:search_intent:')+hashlib.sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()
 value=state.get(key);ttl=state.run(lambda p:p.ttl(state.key(key)))[0]
 valid=False
 if value is not None:
  try:
   if kind.startswith('embed'):ai.validate_vector(value)
   else:ai.Draft202012Validator(schema).validate(value['value'])
   valid=True
  except Exception:pass
 return {'present':value is not None,'valid_shape':valid,'ttl_seconds':ttl,
         'expires_at':(instant+timedelta(seconds=ttl)).isoformat() if ttl>0 else None}
caches={}
for ref in REFERENCES:
 prompt,schema=request_contract(parse_details(ref['query'])[0])
 caches[ref['name']]={'image':probe('embed_image',ref['normalized_sha256']),
  'text':probe('embed_text',hashlib.sha256((prefix+' '+ref['query']).encode()).hexdigest()),
  'a4':probe('generate',hashlib.sha256(prompt.encode()).hexdigest(),schema)}
observed={name:sha(Path('/app')/name) if (Path('/app')/name).is_file() else None for name in EXPECTED}
out={'at':instant.isoformat(),'role':ROLE,'catalog':version,'manifest_sha256':sha(folder/'manifest.json'),
 'items_sha256':sha(folder/'items.parquet'),'counts':manifest['summary'],
 'label_count':len(labels.get('items',{})),'label_states':dict(Counter(x['state'] for x in labels.get('items',{}).values())),
 'label_sha256':sha(lp) if lp.is_file() else None,'style_policy':labels.get('policy_version'),
 'outfit_policy':os.environ.get('OUTFIT_SELECTION_POLICY'),'style_bonus':os.environ.get('STYLE_RANK_BONUS'),
 'AI':ai.public_configuration(),'used':used,'daily_used':daily,'cache':caches,
 'source_hash_count':len(EXPECTED),'source_sha_expected':EXPECTED_SHA,
 'source_mismatches':[name for name,h in EXPECTED.items() if observed[name]!=h],
 'real_redis_ping':state.run(lambda p:p.ping())[0],'provider_calls':0,'mutations':0}
if ROLE=='api-gateway':
 path=Path(os.environ['ACCOUNT_DB_PATH'])
 con=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
 names=[r[0] for r in con.execute("select name from sqlite_master where type='table'") if not r[0].startswith('sqlite_')]
 out['database']={'path':str(path),'journal_mode':con.execute('pragma journal_mode').fetchone()[0],
  'integrity':con.execute('pragma integrity_check').fetchone()[0],
  'counts':{name:con.execute('select count(*) from "'+name.replace('"','""')+'"').fetchone()[0] for name in names}}
 con.close()
print(json.dumps(out,ensure_ascii=False))
"""


def main():
    baseline = json.loads((OUT/'railway-current-baseline.json').read_text())
    inventory = json.loads((ROOT/'output/catalog-label-release-20261203/transfer-inventory.json').read_text())
    expected = {n:h for n,h in inventory['files'].items()
                if n.startswith(('api_gateway/', 'search_engine/', 'rec_models/', 'common/', 'persona/'))
                and n!='persona/.gitkeep'}
    refs = []
    for name, filename, query in REFERENCES:
        body = (ROOT/'output/final-demo-film-20261204/delivery/references'/filename).read_bytes()
        refs.append({'name':name,'query':query,
                     'source_sha256':hashlib.sha256(body).hexdigest(),
                     'normalized_sha256':hashlib.sha256(image_input(body)).hexdigest()})
    result = {'observed_at':datetime.now(timezone.utc).isoformat(), 'references':refs,
              'remote':{}, 'new_provider_calls':0, 'production_mutations':0}
    destination = OUT/'railway-runtime-readonly.json'
    if destination.exists():
        raise ValueError('existing_runtime_record_preserved')
    for role in ROLES:
        binding = ('ROLE='+repr(role)+'\nREFERENCES='+repr(refs)+'\nEXPECTED='+
                   repr(expected)+'\nEXPECTED_SHA='+repr(inventory['source'])+'\n')
        command = ['/usr/bin/ssh','-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes',
                   '-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12',
                   '-i',str(KEY),baseline['services'][role]['instance_id']+'@ssh.railway.com',
                   shlex.join(['python','-c',binding+REMOTE])]
        try:
            reply = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                   text=True, timeout=55)
            result['remote'][role] = (json.loads(reply.stdout) if reply.returncode==0 else
                                     {'remote_error':True,'exit_code':reply.returncode})
        except (subprocess.TimeoutExpired, ValueError) as error:
            result['remote'][role] = {'remote_error':True,'type':type(error).__name__}
        print(json.dumps({'role':role, 'result':result['remote'][role]},ensure_ascii=False),flush=True)
    with destination.open('x') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'saved':str(destination),'new_provider_calls':0,'production_mutations':0}))


if __name__ == '__main__':
    main()
