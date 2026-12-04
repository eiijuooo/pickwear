"""Read-only operating inventory and ledger. No provider calls or mutations."""
import hashlib
import re
from .paths import *

CODE='''import json,os,hashlib
from pathlib import Path
from dotenv import dotenv_values
from common import ai_gateway as ai
from common.redis_state import RedisState
cfg={**dotenv_values('/app/.env',interpolate=False),**os.environ}
from search_engine.config import data_path
data=Path(data_path());version=(data/'index/current').read_text().strip()
folder=data/'index'/version;m=json.loads((folder/'manifest.json').read_text())
lp=Path(cfg.get('STYLE_LABEL_PATH','/nonexistent'));labels=json.loads(lp.read_text()) if lp.is_file() else {}
state=RedisState();ac=ai.configuration()
from collections import Counter
print(json.dumps({'catalog':version,'catalog_sha256':hashlib.sha256((folder/'manifest.json').read_bytes()).hexdigest(),
 'items_sha256':hashlib.sha256((folder/'items.parquet').read_bytes()).hexdigest(),'summary':m['summary'],
 'policy':labels.get('policy_version'),'labels':len(labels.get('items',{})),'held':len(labels.get('held',{})),
 'label_states':dict(Counter(v['state'] for v in labels.get('items',{}).values())),
 'labels_sha256':hashlib.sha256(lp.read_bytes()).hexdigest() if lp.is_file() else None,
 'public_settings':{k:cfg.get(k) for k in ['OUTFIT_SELECTION_POLICY','STYLE_RANK_BONUS','ACCOUNT_AUTH_ENABLED','VITE_STYLE_V2']},
 'AI':ai.public_configuration(),'used':{k:int(state.get('ai:run:'+ac['AI_RUN_ID']+':'+k) or 0) for k in ['embedding','generation']}}))
'''


def main():
 rows,volumes=service_rows()
 result={'at':now(),'services':rows,'volumes':volumes,'runtime':{}}
 for role in ('search-engine','api-gateway'):
  wrapped='import json,traceback\ntry:\n'+''.join(' '+line+'\n' for line in CODE.splitlines())+'except Exception as e:\n print(json.dumps({"probe_error":type(e).__name__,"message":str(e),"line":traceback.extract_tb(e.__traceback__)[-1].lineno}))'
  result['runtime'][role]=remote(rows[role]['instance'],wrapped)
  if 'probe_error' in result['runtime'][role]:
   print(role,result['runtime'][role]);return
 with client() as c:
  r=c.get('/');r.raise_for_status()
  assets=re.findall(r'(?:src|href)="(/assets/[^\"]+)"',r.text)
  result['http']={'html_sha256':hashlib.sha256(r.content).hexdigest(),'status':r.status_code,'assets':{}}
  for url in assets:
   a=c.get(url);a.raise_for_status();result['http']['assets'][url]=hashlib.sha256(a.content).hexdigest()
  result['styles']=c.get('/api/styles').json()
  result['wishlist_route_status']=c.get('/api/wishlist').status_code
 save(OUT/'operating-baseline.json',result)
 print({'catalog':result['runtime']['api-gateway']['catalog'],
        'labels':result['runtime']['api-gateway']['labels'],'used':result['runtime']['search-engine']['used'],
        'wishlist_status':result['wishlist_route_status'],'assets':list(result['http']['assets'])})


if __name__=='__main__':main()
