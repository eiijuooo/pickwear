"""Read exact query caches; approved corrected A4 contract gets at most one try."""
import hashlib
import json
import sys
from common import ai_gateway as ai
from search_engine.query_parser import parse_details
from search_engine.intent import request_contract
from .paths import *

CODE='''import json,hashlib,time
from common import ai_gateway as ai
from common.redis_state import RedisState
from common.ai_policy import AIPolicy,request_policy
s=RedisState();cfg=ai.configuration();out={}
def get(name,kind,payload,schema=None):
 parts=[cfg['QUERY_EMBEDDING_MODEL'] if kind.startswith('embed') else cfg['GENERATION_MODEL'],ai.DIMENSION,ai.INPUT_PROTOCOL,kind,payload,schema]
 if kind=='generate':
  parts+=['generation-v2',cfg.get('AI_DISABLED','1'),cfg.get('GENERATION_THINKING_LEVEL',ai.THINKING_LEVEL)]
  if cfg.get('GENERATION_API_VERSION'):parts.append({'api_version':cfg['GENERATION_API_VERSION']})
 key=('cache:query_embedding:' if kind.startswith('embed') else 'cache:search_intent:')+hashlib.sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()
 value=s.get(key);ttl=s.run(lambda p:p.ttl(s.key(key)))[0];now=time.time()
 out[name]={'value':value if ttl>0 else None,'ttl_at_read':ttl,'observed_epoch':now,'expires_epoch':now+ttl if ttl>0 else None}
get('image','embed_image',INPUT['image_hash'])
prefix=(ai.PROMPTS/'embedding_text.txt').read_text().strip()
get('text','embed_text',hashlib.sha256((prefix+' '+INPUT['query']).encode()).hexdigest())
get('intent','generate',hashlib.sha256(INPUT['prompt'].encode()).hexdigest(),INPUT['schema'])
attempt={'provider_calls':0,'scope':'read_only'}
if INPUT['allow_one'] and not out['intent']['value']:
 policy=AIPolicy('two-persona-demo-price-fix-'+INPUT['name'],frozenset(['A4']),time.time()+2.4,max_calls=1)
 with request_policy(policy):
  try:ai.complete_json(INPUT['prompt'],INPUT['schema'])
  except ai.AIUnavailable as error:attempt['error']=str(error)
 attempt['records']=policy.records
 attempt['provider_calls']=sum(r.get('provider_calls',0) for r in policy.records)
 get('intent','generate',hashlib.sha256(INPUT['prompt'].encode()).hexdigest(),INPUT['schema'])
print(json.dumps({'cache':out,'query':INPUT['query'],'prompt':INPUT['prompt'],'schema':INPUT['schema'],
 'image_hash':INPUT['image_hash'],'model':cfg['QUERY_EMBEDDING_MODEL'],'generation_model':cfg['GENERATION_MODEL'],
 'dimension':ai.DIMENSION,'input_protocol':ai.INPUT_PROTOCOL,'attempt':attempt,
 'used':{k:int(s.get('ai:run:'+cfg['AI_RUN_ID']+':'+k) or 0) for k in ['embedding','generation']}}))
'''


def main():
    baseline=read(OUT/'operating-baseline.json');folder=OUT/'cache';folder.mkdir(exist_ok=True)
    for name,c in CASES.items():
        file=folder/(name+'.json');marker=folder/(name+'-a4-attempt.json')
        prompt,schema=request_contract(parse_details(c['query'])[0])
        allow='--one-a4' in sys.argv and not marker.exists()
        value={'name':name,'image_hash':hashlib.sha256(ai.image_input((OUT/'references'/c['file']).read_bytes())).hexdigest(),
            'query':c['query'],'prompt':prompt,'schema':schema,'allow_one':allow}
        if allow:save(marker,{'reserved_at':now(),'max_attempts':1},exclusive=True)
        result=remote(baseline['services']['search-engine']['instance'],'INPUT='+repr(value)+'\n'+CODE)
        save(file,result)
        print(name,{k:bool(v['value']) for k,v in result['cache'].items()},result['used'],result['attempt']['provider_calls'])


if __name__=='__main__':main()
