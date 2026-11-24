"""Real Redis reply loss: distinguish uncertain acknowledgement from no write."""
import json
import os
from pathlib import Path
import socket
import socketserver
from threading import Event,Thread
from time import sleep,perf_counter
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from rec_models.bandit_store import BanditStore,REDIS_TIMEOUT,RECONNECT_COOLDOWN
from common.redis_state import RedisState
from api_gateway.features import Features

armed=Event()
class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        upstream=socket.create_connection(('redis',6379))
        def copy(source,target,delay):
            try:
                while data:=source.recv(65536):
                    if delay and armed.is_set():armed.clear();sleep(.4)
                    target.sendall(data)
            except OSError:pass
        thread=Thread(target=copy,args=(self.request,upstream,False),daemon=True);thread.start()
        copy(upstream,self.request,True);upstream.close()
class Server(socketserver.ThreadingTCPServer):
    daemon_threads=True
server=Server(('127.0.0.1',0),Relay);Thread(target=server.serve_forever,daemon=True).start()
direct=redis.Redis(host='redis',decode_responses=True)
client=redis.Redis(host='127.0.0.1',port=server.server_address[1],decode_responses=True,socket_timeout=REDIS_TIMEOUT,
                   retry=Retry(NoBackoff(),0),retry_on_timeout=False)
client.ping()
store=BanditStore(client,'late-reply:'+os.environ['PROBE_LABEL']+':');features=Features(RedisState(store));user='exclusive-test'
armed.set();start=perf_counter()
try:features.select(user,{'value':100},{},{'target_audience':'men','preferred_fit':'regular'});error=None
except Exception as exc:error=type(exc).__name__
duration=(perf_counter()-start)*1000;sleep(.5)
key=store.prefix+'user:'+user+':'
late={'scores':direct.hgetall(key+'persona_scores'),'version':direct.get(key+'feature_version')}
sleep(RECONNECT_COOLDOWN+.1)
features.select(user,{'value':100},{},{})
same=features.read(user)
features.select(user,{'quality':100},{},{})
latest=features.read(user)
result={'reported_error':error,'elapsed_ms':duration,'committed_after_timeout_observation':late,
        'same_value_retry':same,'latest':latest,'provider_calls':0,
        'interpretation':'Select acknowledgement can be unknown after a dispatched write; retry increments version but preserves the selected values.'}
with Path(os.environ['PROBE_OUT']).open('x') as f:json.dump(result,f,indent=2)
store._executor.shutdown(wait=True);server.shutdown();server.server_close()
print(json.dumps({'reported_error':error,'late_committed':bool(late['scores']),'same_version':same['feature_version'],'latest_version':latest['feature_version'],'latest':latest['persona_scores']}))
