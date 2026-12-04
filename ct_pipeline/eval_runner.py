"""Fresh per-run local workers + Redis prefix; no Docker socket or reset."""
import argparse,json,os,socket,subprocess,sys,time
from pathlib import Path
from uuid import uuid4
from datetime import datetime,timezone
import httpx
from common.redis_state import RedisState,StateUnavailable
from rec_models.bandit_store import BanditStore

READY_SECONDS=90
EVAL_TIMEOUT=1800
LOCK_SECONDS=2100
ROOT=Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]


def worker_state(state):
    # Separate bounded-I/O executor from the monitor, sharing only Redis's
    # thread-safe connection pool and key prefix. No counters are reset.
    return RedisState(BanditStore(state.bandit.client,state.prefix)) if state else RedisState()


def run(kind='m6',state=None):
    state=worker_state(state);identity=uuid4().hex
    try:lock=state.run(lambda p:p.set(state.key('ct:eval_lock'),identity,nx=True,ex=LOCK_SECONDS))[0]
    except StateUnavailable:
        state.bandit._executor.shutdown(wait=False)
        return {'status':'unconfirmed','reason':'redis_lock_unavailable'}
    if not lock:
        state.bandit._executor.shutdown(wait=False)
        return {'status':'skipped','reason':'evaluation_already_running'}
    run_id=kind+'-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+identity[:8]
    env={**os.environ,'AI_DISABLED':'1','REDIS_KEY_PREFIX':'evaluation:'+identity+':','EVAL_NAMESPACE':'evaluation:'+identity+':',
         'DATA_DIR':str(ROOT/'data'),'EVAL_REDIS':os.environ.get('REDIS_URL','redis://redis:6379/0')}
    ports=[port() for _ in range(3)];workers=[];streams=[]
    for name,p in zip(('GATEWAY','SEARCH','REC'),ports):env['EVAL_'+name]=f'http://127.0.0.1:{p}'
    env.update(SEARCH_ENGINE_URL=env['EVAL_SEARCH'],REC_MODELS_URL=env['EVAL_REC'])
    logdir=ROOT/'evaluation/reports'/('worker-'+run_id);logdir.mkdir(exist_ok=False)
    state.set('ct:eval_state',{'status':'running','run_id':run_id,'namespace':env['EVAL_NAMESPACE']},LOCK_SECONDS)
    result={'status':'failed','run_id':run_id}
    try:
        for module,p in zip(('evaluation.local_gateway','search_engine.app','rec_models.app'),ports):
            log=(logdir/(module+'.log')).open('x',encoding='utf-8');streams.append(log)
            workers.append(subprocess.Popen([sys.executable,'-B','-m','uvicorn',module+':app','--host','127.0.0.1','--port',str(p)],env=env,stdout=log,stderr=log))
        with httpx.Client(timeout=3,trust_env=False) as client:
            for p in ports:
                until=time.monotonic()+READY_SECONDS
                while time.monotonic()<until:
                    try:
                        if client.get(f'http://127.0.0.1:{p}/health').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.5)
                else:raise RuntimeError('evaluation_worker_not_ready')
        command=([sys.executable,'-B','-m','evaluation.run_eval','--no-ai','--runtime-only','--run-id',run_id]
                 if kind=='m6' else [sys.executable,'-B','-m','evaluation.run_ab',run_id])
        with (logdir/'evaluation.log').open('x',encoding='utf-8') as log:
            completed=subprocess.run(command,env=env,stdout=log,stderr=log,timeout=EVAL_TIMEOUT)
        path=ROOT/'evaluation/reports'/run_id/'metadata.json'
        if completed.returncode or not path.exists() or not json.loads(path.read_text()).get('completed'):
            raise RuntimeError('evaluation_incomplete')
        result={'status':'completed','run_id':run_id,'completed_at':datetime.now(timezone.utc).isoformat()}
        if kind=='m6':state.set('ct:last_eval',result,365*24*3600)
    except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired) as error:
        result.update(reason=type(error).__name__+':'+str(error))
    finally:
        for process in workers:
            process.terminate()
        for process in workers:
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        for stream in streams:stream.close()
        try:
            state.set('ct:eval_state',result,365*24*3600)
            state.eval("if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) end return 0",['ct:eval_lock'],[identity])
        except StateUnavailable:result={**result,'state_saved':False,'state_reason':'redis_unavailable'}
        finally:state.bandit._executor.shutdown(wait=False)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--kind',choices=['m6','ab'],default='m6')
    print(json.dumps(run(parser.parse_args().kind)),flush=True)
