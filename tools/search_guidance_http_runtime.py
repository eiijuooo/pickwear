"""Isolated real HTTP roles; real Redis/catalog, cached A3 and explicit boundary faults.

Never loads .env. All sockets are restricted to the named test ports on loopback.
Uploads/product bytes use a local test store, NOT an operational MinIO connection.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time
from threading import Thread
from queue import Queue, Full
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('PICKWEAR_GUIDANCE_TEST_DIR', ROOT/'tmp/search-guidance-integration-20261124'))
PORTS = {16389, 19400, 19401, 19402, 19403, 19404, 19405, 19406, 19407}
PREFIX = 'guidance-integration:'
REDIS_HOST = os.environ.get('PICKWEAR_TEST_REDIS_HOST','127.0.0.1')
REDIS_PORT = int(os.environ.get('PICKWEAR_TEST_REDIS_PORT','16389'))
SEARCH_HOST = os.environ.get('PICKWEAR_TEST_SEARCH_HOST','127.0.0.1')
LOG_QUEUE = Queue(maxsize=10000)
CONFIG = {'AI_DISABLED':'0', 'LLM_PROVIDER':'gemini', 'LLM_API_KEY':'isolated-cache-only-never-a-real-key',
    'QUERY_EMBEDDING_MODEL':'gemini-embedding-2', 'EMBEDDING_DIM':'768',
    'GENERATION_MODEL':'gemini-3.1-flash-lite', 'GENERATION_THINKING_LEVEL':'MINIMAL',
    'AI_DAILY_LIMIT':'0', 'AI_RUN_ID':'isolated-no-provider',
    'AI_RUN_EMBEDDING_LIMIT':'0', 'AI_RUN_GENERATION_LIMIT':'0'}


def faults():
    return json.loads((OUT/'faults.json').read_text(encoding='utf-8'))


def log(role, value):
    # Diagnostic disk IO must not consume the measured Redis deadline.
    try: LOG_QUEUE.put_nowait((role,{'time':time.time(), **value}))
    except Full: raise RuntimeError('test diagnostic queue exhausted')


def write_logs():
    while True:
        role,value=LOG_QUEUE.get()
        with (OUT/(role+'.jsonl')).open('a',encoding='utf-8') as file:
            file.write(json.dumps(value,ensure_ascii=False)+'\n')
        LOG_QUEUE.task_done()


def install_network_guard(role):
    connect = socket.socket.connect
    hosts={'127.0.0.1','::1'}
    for host in (REDIS_HOST,SEARCH_HOST):
        hosts.update(row[4][0] for row in socket.getaddrinfo(host,None))
    ports=PORTS|{REDIS_PORT}
    def guarded(sock, address):
        if isinstance(address, tuple) and address[0] in hosts and address[1] in ports:
            return connect(sock, address)
        log(role, {'blocked_network':str(address)})
        raise OSError('test external network forbidden')
    socket.socket.connect = guarded


class TestStore:
    """Real bytes on disk; no fake product or API response."""
    def __init__(self):
        self.store = self
    def call(self, name):
        assert name == 'head_bucket'
        return {}
    def upload(self, body):
        key = uuid4().hex+'.png'
        folder=OUT/'uploads';folder.mkdir(exist_ok=True)
        (folder/key).write_bytes(body)
        return key
    def get(self, item_id, size):
        file=ROOT/'tmp/v1-search-guidance-20261124/assets'/f'{item_id}.image'
        if not file.is_file(): raise KeyError('sample_image_not_preserved')
        return file.read_bytes(), 'image/webp'


def main():
    Thread(target=write_logs,daemon=True).start()
    parser=argparse.ArgumentParser()
    parser.add_argument('--role',choices=['gateway','search','rec'],required=True)
    parser.add_argument('--name',required=True)
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--code-root',type=Path,default=ROOT)
    parser.add_argument('--search-port',type=int,default=19402)
    args=parser.parse_args()
    assert args.port in PORTS and args.search_port in PORTS
    sys.path.insert(0,str(args.code_root))
    os.environ.update(REDIS_URL=f'redis://{REDIS_HOST}:{REDIS_PORT}/0', REDIS_KEY_PREFIX=PREFIX,
        DATA_DIR=str(ROOT/'data'), SEARCH_ENGINE_URL=f'http://{SEARCH_HOST}:{args.search_port}',
        REC_MODELS_URL='http://127.0.0.1:19403', AI_DISABLED='0',
        LLM_API_KEY='', AI_AUDIT_LOG='', AI_AUDIT_PATH='', APP_NAME='Pickwear',
        PERSONA_REGISTRY=str(ROOT/'persona/persona_registry.json'))
    import redis
    from common import ai_gateway
    from common.ai_policy import CURRENT
    from common.redis_state import RedisState
    from rec_models.bandit_store import BanditStore
    if os.environ.get('PICKWEAR_REDIS_DIAGNOSTICS') == '1':
        from v1_functional_redis_diagnostics import install
        install(log, args.name)
    from rec_models.catalog import RecCatalog
    from search_engine.config import DEFAULT_MODES
    # Replace configuration BEFORE any app imports; never read production secrets.
    ai_gateway.configuration=lambda:dict(CONFIG)
    ai_gateway.prepare_sdk=lambda:None
    client=redis.Redis(host=REDIS_HOST,port=REDIS_PORT,decode_responses=True)
    client.ping()
    state=RedisState(BanditStore(client,PREFIX))
    def forbidden_provider(*a,**kw):
        log(args.name, {'provider_boundary_called':True})
        raise AssertionError('provider forbidden')
    cached=ai_gateway.Gateway(state,CONFIG,forbidden_provider)
    ai_gateway.instance=lambda:cached
    ai_gateway.close_clients=lambda:None
    catalog=RecCatalog(ROOT/'data',ROOT/'persona/persona_registry.json')
    if args.role=='search':
        from search_engine.engine import SearchEngine
        from search_engine.intent_cache import IntentCache
        from search_engine.app import create_app
        class SearchAI:
            def embed_text(self, text):
                return cached.embed_text(text)
            def embed_image(self, image):
                mode=faults().get('photo','')
                if mode=='limit':
                    # Empty test namespace + actual atomic zero-limit reservation.
                    denied=ai_gateway.Gateway(RedisState(BanditStore(client,PREFIX+'empty:')),CONFIG,forbidden_provider)
                    return denied.embed_image(image)
                if mode in ('timeout','connection'):
                    reason='timeout' if mode=='timeout' else 'provider_transport_or_server'
                    policy=CURRENT.get()
                    if policy: policy.records.append({'point':'A3','kind':'embed_image','status':'fail',
                        'provider_calls':0,'failure_category':reason,'test_fault':True})
                    log(args.name, {'injected_photo_fault':mode,'request_id':policy.request_id if policy else None})
                    if mode=='timeout':raise ai_gateway.AIUnavailable('timeout')
                    raise ai_gateway.AIUnavailable('provider_transport_or_server')
                return cached.embed_image(image)
            def complete_json(self,*a):
                policy=CURRENT.get()
                if policy:policy.records.append({'point':'A4','kind':'generate','status':'fail',
                    'provider_calls':0,'failure_category':'timeout','test_fault':True})
                raise ai_gateway.AIUnavailable('timeout')
        engine=SearchEngine(catalog,DEFAULT_MODES,SearchAI(),False,IntentCache(state,catalog.version))
        app=create_app(engine)
    elif args.role=='rec':
        from rec_models.recommend_service import RecommendService
        from rec_models.app import create_app
        app=create_app(RecommendService(catalog,BanditStore(client,PREFIX),DEFAULT_MODES))
    else:
        from api_gateway.service import GatewayService
        from api_gateway.app import create_app
        # Only the gateway test identity can be denied HSET for a real failed save.
        client.execute_command('ACL','SETUSER','guidance-gateway','on','nopass','~*','+@all')
        gwclient=redis.Redis(host=REDIS_HOST,port=REDIS_PORT,username='guidance-gateway',decode_responses=True)
        service=GatewayService(catalog,json.loads((ROOT/'persona/persona_registry.json').read_text(encoding='utf-8')),
            RedisState(BanditStore(gwclient,PREFIX)),TestStore())
        app=create_app(service)
    from starlette.responses import JSONResponse
    @app.middleware('http')
    async def test_boundary(request, call_next):
        if request.url.path=='/__test/control':
            if request.method=='POST':
                value=await request.json()
                assert set(value)<= {'photo','save_fail','read_features_fail','features_ms','search_ms','save_ms','transport_once'}
                (OUT/'faults.json').write_text(json.dumps(value),encoding='utf-8')
            return JSONResponse(faults())
        control=faults()
        path=request.url.path
        delay=(control.get('features_ms',0) if path.startswith('/api/features/') else
            control.get('save_ms',0) if path=='/api/onboarding/select' else
            control.get('search_ms',0) if path in ('/api/personalized-search','/api/recommend') else 0)
        if delay:await asyncio.sleep(delay/1000)
        fail=control.get('save_fail',False) and path=='/api/onboarding/select'
        read_fail=control.get('read_features_fail',False) and path=='/api/recommend'
        if fail:client.execute_command('ACL','SETUSER','guidance-gateway','-hset')
        if read_fail:client.execute_command('ACL','SETUSER','guidance-gateway','-hgetall')
        started=time.time()
        try:
            response=await call_next(request)
            log(args.name, {'path':path,'status':response.status_code,
                'request_id':request.headers.get('X-Request-ID'),
                'ai_allow':request.headers.get('X-AI-Allow'),'elapsed_ms':(time.time()-started)*1000})
            return response
        finally:
            if fail:client.execute_command('ACL','SETUSER','guidance-gateway','+hset')
            if read_fail:client.execute_command('ACL','SETUSER','guidance-gateway','+hgetall')
    import uvicorn
    log(args.name, {'startup':True,'catalog':catalog.version,'code_root':str(args.code_root),
        'role':args.role,'port':args.port,'redis':f'{REDIS_HOST}:{REDIS_PORT}','real_provider_allowed':False})
    async def serve():
        # Windows creates an internal socketpair while constructing the loop.
        # Install the outbound guard once that internal loop setup is complete.
        install_network_guard(args.name)
        await uvicorn.Server(uvicorn.Config(app,host=os.environ.get('PICKWEAR_TEST_BIND','127.0.0.1'),port=args.port,
            log_level='warning',access_log=False)).serve()
    asyncio.run(serve())


if __name__=='__main__':main()
