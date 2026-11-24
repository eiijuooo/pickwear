"""Start only the isolated roles required for the final compatibility checks."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/railway-guidance-release-20261124'
OLD=ROOT/'tmp/search-guidance-integration-20261124/old-code'
sys.path.insert(0,str(ROOT))
from common.ai_gateway import INPUT_PROTOCOL,DIMENSION,EMBEDDING_MODEL,image_input,PROMPTS
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
import redis


def main():
    if (OUT/'workers.json').exists():raise SystemExit('Preserve existing worker evidence; do not relaunch.')
    for port in range(19400,19408):
        with socket.socket() as probe:
            probe.settimeout(.3)
            if probe.connect_ex(('127.0.0.1',port))==0:raise SystemExit('Test port occupied')
    client=redis.Redis(host='127.0.0.1',port=16389,decode_responses=True);assert client.ping()
    state=RedisState(BanditStore(client,'guidance-integration:'))
    vectors=json.loads((ROOT/'tmp/railway-20261123/demo-final/cached-inputs.json').read_text(encoding='utf-8'))['vectors']
    text=(PROMPTS/'embedding_text.txt').read_text(encoding='utf-8').strip()+' 카키 바지 주말 산책'
    photo=image_input((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes())
    for kind,payload,key in [('embed_text',text.encode(),'text_embedding'),('embed_image',photo,'photo_embedding')]:
        contract=json.dumps([EMBEDDING_MODEL,DIMENSION,INPUT_PROTOCOL,kind,hashlib.sha256(payload).hexdigest(),None],sort_keys=True)
        state.set('cache:query_embedding:'+hashlib.sha256(contract.encode()).hexdigest(),vectors[key],86400)
    (OUT/'faults.json').write_text('{}',encoding='utf-8')
    env={**os.environ,'PICKWEAR_GUIDANCE_TEST_DIR':str(OUT)}
    workers=[('rec','rec',19403,ROOT),('search','search-new',19402,ROOT),('search','search-old',19406,OLD),
             ('gateway','gateway-new',19400,ROOT),('gateway','gateway-old',19407,OLD)]
    result=[]
    for role,name,port,code in workers:
        args=[sys.executable,'-X','utf8',str(ROOT/'tools/search_guidance_http_runtime.py'),
            '--role',role,'--name',name,'--port',str(port),'--code-root',str(code),'--search-port','19401']
        with (OUT/(name+'.log')).open('x',encoding='utf-8') as log:
            process=subprocess.Popen(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        result.append({'name':name,'pid':process.pid,'port':port,'code_root':str(code)})
    (OUT/'workers.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'started':len(result),'test_redis':client.info()['redis_version'],'provider_allowed':False}))


if __name__=='__main__':main()
