"""Isolated cached-vector quality path, zero limits and deliberately invalid key."""
import hashlib
import json
import time
import redis
from dotenv import dotenv_values
from price_stability_stack import ROOT, OUT, NET, data, docker, read, save, HOST_PORTS, PORTS, MEMORY
from common.ai_gateway import EMBEDDING_MODEL, DIMENSION, INPUT_PROTOCOL, image_input, PROMPTS


def main():
    config = dict(dotenv_values(OUT / 'runtime.env'))
    assert config['AI_RUN_EMBEDDING_LIMIT'] == config['AI_RUN_GENERATION_LIMIT'] == config['AI_DAILY_LIMIT'] == '0'
    config.update(AI_DISABLED='0', LLM_PROVIDER='gemini', LLM_API_KEY='isolated-cache-only-not-a-real-key',
                  QUERY_EMBEDDING_MODEL=EMBEDDING_MODEL, EMBEDDING_DIM=str(DIMENSION),
                  GENERATION_MODEL='gemini-3.1-flash-lite', GENERATION_THINKING_LEVEL='MINIMAL')
    env = OUT / 'cache-only.env'
    env.write_text(''.join(f'{k}={v}\n' for k,v in config.items()))
    vectors = read(ROOT / 'tmp/railway-20261123/demo-final/cached-inputs.json')['vectors']
    text = (PROMPTS / 'embedding_text.txt').read_text(encoding='utf-8').strip() + ' 카키 바지 주말 산책'
    photo = image_input((ROOT / 'output/railway-demo-20261204/테스트 바지.png').read_bytes())
    state = redis.Redis(host='127.0.0.1', port=16400)
    for kind,payload,name in [('embed_text',text.encode(),'text_embedding'),('embed_image',photo,'photo_embedding')]:
        contract = json.dumps([EMBEDDING_MODEL,DIMENSION,INPUT_PROTOCOL,kind,hashlib.sha256(payload).hexdigest(),None],sort_keys=True)
        key = 'stability:cache:query_embedding:' + hashlib.sha256(contract.encode()).hexdigest()
        state.set(key,json.dumps(vectors[name]),ex=86400)
    stack = read(OUT / 'stack.json'); extra = {}
    for role in ('search-engine','api-gateway'):
        assert docker('inspect',stack[role]['name'],'--format','{{.Id}}') == stack[role]['id']
        docker('stop', stack[role]['name'])
        name = NET + '-cache-' + role
        args = ['run','-d','--name',name,'--network',NET,'--network-alias',role,
                '--memory',MEMORY[role],'--cpus','2','--env-file',str(env),'-e','APP_ROLE='+role,
                '-e',f'PORT={PORTS[role]}','--mount',f'type=bind,source={data(role)},target=/state,readonly',
                '-p',f'127.0.0.1:{HOST_PORTS[role]}:{PORTS[role]}']
        extra[role] = {'name':name,'id':docker(*args,stack[role]['image']),'image':stack[role]['image']}
        docker('network','connect','bridge',name)
    save('cache-stack.json',extra)
    save('cache-guard.json',{'network':NET,'provider_key':'invalid test placeholder; no production key',
         'generation_limit':0,'embedding_limit':0,'daily_limit':0,'source':'existing success vectors only',
         'source_sha256':hashlib.sha256((ROOT/'tmp/railway-20261123/demo-final/cached-inputs.json').read_bytes()).hexdigest()})


if __name__ == '__main__': main()
