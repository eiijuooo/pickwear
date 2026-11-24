"""Exercise the actual image module against isolated Redis; retain late writes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from threading import Event
from time import perf_counter,sleep
import redis
from rec_models.bandit_store import BanditStore,REDIS_TIMEOUT,RECONNECT_COOLDOWN
from common.redis_state import RedisState
from api_gateway.features import Features

OUT=Path(os.environ['PROBE_OUT'])
LABEL=os.environ['PROBE_LABEL']
PREFIX='probe:'+LABEL+':'
client=redis.Redis.from_url(os.environ['REDIS_URL'],decode_responses=True,socket_timeout=2)
report={'label':LABEL,'redis_version':client.info()['redis_version'],'batch_limit_ms':REDIS_TIMEOUT*1000,'cases':{}}


def call(store,pipe):
    start=perf_counter();timing={}
    try:return {'ok':True,'value':store._execute(pipe,timing),'ms':(perf_counter()-start)*1000,'timing':timing}
    except Exception as e:return {'ok':False,'error':str(e),'ms':(perf_counter()-start)*1000,'timing':timing}


def pipeline():return client.pipeline().ping()


store=BanditStore.from_env()
report['cases']['sequential']=[call(store,pipeline()) for _ in range(10)]
store._executor.shutdown(wait=True)

store=BanditStore.from_env();entered=Event();release=Event();p=pipeline();original=p.execute
def delayed():entered.set();release.wait(2);return original()
p.execute=delayed
with ThreadPoolExecutor(max_workers=2) as threads:
    a=threads.submit(call,store,p);assert entered.wait(1)
    b=threads.submit(call,store,pipeline());sleep(.03);release.set()
    report['cases']['healthy_overlap']=[a.result(),b.result()]
store._executor.shutdown(wait=True)

store=BanditStore.from_env();entered=Event();p=client.pipeline().incr(PREFIX+'inflight_write');original=p.execute
def slow_io():entered.set();sleep(.35);return original()
p.execute=slow_io
with ThreadPoolExecutor(max_workers=7) as threads:
    a=threads.submit(call,store,p);assert entered.wait(1)
    peers=[threads.submit(call,store,client.pipeline().incr(PREFIX+'waiting_write')) for _ in range(6)]
    report['cases']['slow_with_waiters']={'first':a.result(),'waiters':[f.result() for f in peers]}
store._executor.shutdown(wait=True)
report['cases']['slow_with_waiters'].update(late_first_write=client.get(PREFIX+'inflight_write'),waiting_writes=client.get(PREFIX+'waiting_write'))

# Deliberate executor start delay, distinct from an already dispatched Redis write.
store=BanditStore.from_env();submit=store._executor.submit
def lagged(fn):
    def later():sleep(.35);return fn()
    return submit(later)
store._executor.submit=lagged
row=call(store,client.pipeline().incr(PREFIX+'expired_start'))
store._executor.shutdown(wait=True)
report['cases']['expired_worker_start']={**row,'redis_write':client.get(PREFIX+'expired_start')}

# Real server write pause, actual production socket timeout, then same-value retry.
store=BanditStore.from_env();store.prefix=PREFIX+'state:';features=Features(RedisState(store));user='late-save'
client.execute_command('CLIENT','PAUSE',350,'WRITE')
start=perf_counter()
try:features.select(user,{'value':100},{},{'target_audience':'men','preferred_fit':'regular'});failure=None
except Exception as e:failure=type(e).__name__
elapsed=(perf_counter()-start)*1000;sleep(.5)
key=store.prefix+'user:'+user+':'
late={'scores':client.hgetall(key+'persona_scores'),'version':client.get(key+'feature_version')}
sleep(RECONNECT_COOLDOWN+.1)
features.select(user,{'value':100},{},{})
same=features.read(user)
features.select(user,{'quality':100},{},{})
final=features.read(user)
report['cases']['real_server_pause_save']={'reported_error':failure,'wall_ms':elapsed,'after_late_completion':late,
    'same_value_retry':same,'new_value_final':final,'note':'Writes already dispatched may commit after caller timeout; no exactly-once claim for select.'}
store._executor.shutdown(wait=True)

# Actual Redis permission error then normal reconnect after existing cooldown.
acl='probe-'+LABEL;client.execute_command('ACL','SETUSER',acl,'on','nopass','~*','+@all','-ping')
restricted=redis.Redis(host='redis',username=acl,decode_responses=True,socket_timeout=REDIS_TIMEOUT)
store=BanditStore(restricted);failed=call(store,restricted.pipeline().ping())
client.execute_command('ACL','SETUSER',acl,'+ping');during=call(store,restricted.pipeline().ping())
sleep(RECONNECT_COOLDOWN+.1);recovered=call(store,restricted.pipeline().ping())
report['cases']['reconnect']={'failed':failed,'cooldown':during,'recovered':recovered}
store._executor.shutdown(wait=True)

with OUT.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
print(json.dumps({'label':LABEL,'healthy_overlap':[r['ok'] for r in report['cases']['healthy_overlap']],
    'expired_worker_wrote':report['cases']['expired_worker_start']['redis_write'],
    'reconnected':recovered['ok'],'late_save':late}))
