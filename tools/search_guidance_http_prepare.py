"""Prepare isolated snapshots, Redis vector cache, and worker processes; no .env."""
import hashlib
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/search-guidance-integration-20261124'
BEFORE='3d7c21343c9a4484993f479af28f8238ae9b95d3'
OLD='b1066da17f466a3cc1f2e616a80c375bdf36533e'
sys.path.insert(0,str(ROOT))
from common.ai_gateway import INPUT_PROTOCOL,DIMENSION,EMBEDDING_MODEL,image_input,PROMPTS
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
import redis

def main():
    OUT.mkdir(exist_ok=True)
    # Refuse a second launch before changing caches, controls, or PID evidence.
    for port in range(19400, 19408):
        with socket.socket() as probe:
            probe.settimeout(.3)
            if probe.connect_ex(('127.0.0.1', port)) == 0:
                raise SystemExit(f'Test port {port} already in use; stop the recorded test workers first.')
    if (OUT/'workers.json').exists():
        raise SystemExit('Existing worker evidence found; preserve it and use a fresh run directory.')
    for name,sha in [('before-code',BEFORE),('old-code',OLD)]:
        folder=OUT/name
        if not folder.exists():
            archive=subprocess.check_output(['git','archive','--format=zip',sha,
                'api_gateway','common','search_engine','rec_models','persona'],cwd=ROOT)
            with zipfile.ZipFile(io.BytesIO(archive)) as z:z.extractall(folder)
    client=redis.Redis(host='127.0.0.1',port=16389,decode_responses=True)
    assert client.ping()
    state=RedisState(BanditStore(client,'guidance-integration:'))
    vectors=json.loads((ROOT/'tmp/railway-20261123/demo-final/cached-inputs.json').read_text(encoding='utf-8'))['vectors']
    text=(PROMPTS/'embedding_text.txt').read_text(encoding='utf-8').strip()+' 카키 바지 주말 산책'
    photo=image_input((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes())
    keys={}
    for kind,payload,key in [('embed_text',text.encode(),'text_embedding'),('embed_image',photo,'photo_embedding')]:
        contract=json.dumps([EMBEDDING_MODEL,DIMENSION,INPUT_PROTOCOL,kind,hashlib.sha256(payload).hexdigest(),None],sort_keys=True)
        cache='cache:query_embedding:'+hashlib.sha256(contract.encode()).hexdigest()
        state.set(cache,vectors[key],86400)
        keys[kind]={'key':state.key(cache),'ttl':client.ttl(state.key(cache))}
    (OUT/'test-cache.json').write_text(json.dumps(keys,indent=2),encoding='utf-8')
    (OUT/'faults.json').write_text('{}',encoding='utf-8')
    workers=[('rec','rec',19403,ROOT,19402),('search','search-new',19402,ROOT,19402),
        ('search','search-before',19405,OUT/'before-code',19402),('search','search-old',19406,OUT/'old-code',19402),
        ('gateway','gateway-new',19400,ROOT,19401),('gateway','gateway-before',19404,OUT/'before-code',19405),
        ('gateway','gateway-old',19407,OUT/'old-code',19401)]
    pids=[]
    for role,name,port,source,search_port in workers:
        args=[sys.executable,'-X','utf8',str(ROOT/'tools/search_guidance_http_runtime.py'),
            '--role',role,'--name',name,'--port',str(port),'--code-root',str(source),'--search-port',str(search_port)]
        with (OUT/(name+'.log')).open('a',encoding='utf-8') as log:
            p=subprocess.Popen(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        pids.append({'name':name,'pid':p.pid,'port':port,'code_root':str(source)})
    (OUT/'workers.json').write_text(json.dumps(pids,indent=2),encoding='utf-8')
    print(json.dumps({'started':pids,'redis_version':client.info()['redis_version'],'provider_calls':0}))

if __name__=='__main__':main()
