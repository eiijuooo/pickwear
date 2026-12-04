"""Opt-in isolated worker probe. Never imported by production apps.

Logs timing only; no headers, input bodies, credentials or product data.
Profile overhead is deliberately excluded from acceptance benchmarks.
"""
import asyncio,contextvars,importlib,json,os,sys,time,threading,functools
from pathlib import Path
from uuid import uuid4
INTERVAL=.02
MS=1000
PROFILE=contextvars.ContextVar('probe_id',default=None)
PARENT=contextvars.ContextVar('probe_parent',default=None)
LOCK=threading.Lock()
OUTPUT=None
def emit(row):
    row.update(at=time.time(),pid=os.getpid(),probe_id=PROFILE.get(),parent=PARENT.get())
    with LOCK:OUTPUT.write(json.dumps(row)+'\n');OUTPUT.flush()
def clocks():
    try:
        parts=Path(f'/proc/self/task/{threading.get_native_id()}/schedstat').read_text().split()
        scheduled,waiting=int(parts[0])/1e6,int(parts[1])/1e6
    except OSError:scheduled=waiting=None
    return time.perf_counter(),time.thread_time(),scheduled,waiting
def elapsed(start):
    end=clocks()
    return {'wall_ms':(end[0]-start[0])*MS,'thread_cpu_ms':(end[1]-start[1])*MS,
            'sched_runtime_ms':end[2]-start[2] if end[2] is not None else None,
            'runqueue_wait_ms':end[3]-start[3] if end[3] is not None else None}
def install():
    import starlette.concurrency as concurrency
    original=concurrency.run_in_threadpool
    async def pool(fn,*args,**kwargs):
        submitted=time.perf_counter();probe=PROFILE.get()
        def invoke():
            start=clocks();queue=(start[0]-submitted)*MS
            try:return fn(*args,**kwargs)
            finally:emit({'kind':'threadpool','operation':getattr(fn,'__qualname__',str(type(fn))),'queue_ms':queue,**elapsed(start)})
        return await original(invoke)
    concurrency.run_in_threadpool=pool
    from common.pipeline import Pipeline
    step=Pipeline.step
    def measured(self,stage,name,count,source,operation,*args,**kwargs):
        ident=uuid4().hex;parent=PARENT.get()
        def invoke():
            start=clocks();token=PARENT.set(ident)
            try:return operation()
            finally:
                timing=elapsed(start);PARENT.reset(token)
                emit({'kind':'stage','stage':stage,'span_id':ident,'parent_span_id':parent,**timing})
        return step(self,stage,name,count,source,invoke,*args,**kwargs)
    Pipeline.step=measured
    import common.http_json as http_json
    render=http_json.json_response
    def rendered(*args,**kwargs):
        start=clocks()
        try:return render(*args,**kwargs)
        finally:emit({'kind':'serialization',**elapsed(start)})
    http_json.json_response=rendered
    from common.redis_state import RedisState
    redis_run=RedisState.run
    def redis_measured(self,*args,**kwargs):
        start=clocks()
        try:return redis_run(self,*args,**kwargs)
        finally:emit({'kind':'redis_wait_including_executor',**elapsed(start)})
    RedisState.run=redis_measured
    import httpx
    send=httpx.AsyncClient.send
    async def sending(self,request,*args,**kwargs):
        started=time.perf_counter();error=None
        try:return await send(self,request,*args,**kwargs)
        except BaseException as e:error=type(e).__name__;raise
        finally:emit({'kind':'http_wait','path':request.url.path,'wall_ms':(time.perf_counter()-started)*MS,'error_type':error})
    httpx.AsyncClient.send=sending
class Probe:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        headers=dict(scope.get('headers',[]));probe=headers.get(b'x-request-id',b'').decode() or uuid4().hex
        token=PROFILE.set(probe);start=time.perf_counter();chunks=[];lags=[]
        async def lag():
            while True:
                before=time.perf_counter();await asyncio.sleep(INTERVAL)
                lags.append(max(0,(time.perf_counter()-before-INTERVAL)*MS))
        task=asyncio.create_task(lag())
        async def sent(message):
            if message['type']=='http.response.body':chunks.append(message.get('body',b''))
            await send(message)
        try:await self.app(scope,receive,sent)
        finally:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
            try:response_id=json.loads(b''.join(chunks)).get('request_id')
            except (ValueError,AttributeError):response_id=None
            emit({'kind':'request','path':scope['path'],'response_request_id':response_id,'wall_ms':(time.perf_counter()-start)*MS,
                  'event_loop_lag_max_ms':max(lags,default=0),'event_loop_lag_samples':len(lags)})
            PROFILE.reset(token)
def main():
    global OUTPUT
    module,port=sys.argv[1:3]
    OUTPUT=(Path(os.environ['PROFILE_DIR'])/(module+'.profile.jsonl')).open('x')
    install();app=importlib.import_module(module).app
    import uvicorn
    uvicorn.run(Probe(app),host='127.0.0.1',port=int(port),access_log=False)
if __name__=='__main__':main()
