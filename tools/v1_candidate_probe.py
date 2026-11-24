"""Test-only sitecustomize. Async local-volume timing, never keys or payloads."""
import os
if os.environ.get('PW_PROBE')=='1':
    import json
    from queue import Queue
    from threading import Thread
    from time import perf_counter,monotonic
    from common.ai_policy import CURRENT
    from rec_models.bandit_store import BanditStore
    events=Queue(maxsize=20000)
    def writer():
        with open('/tmp/redis-probe.jsonl','a',encoding='utf-8') as stream:
            while True:
                stream.write(json.dumps(events.get())+'\n');stream.flush();events.task_done()
    Thread(target=writer,daemon=True).start()
    original=BanditStore._execute
    def measured(self,pipe,timing=None):
        started=perf_counter();policy=CURRENT.get();detail=timing if timing is not None else {}
        commands=[str(args[0]) for args,_ in pipe.command_stack]
        row={'request_id':policy.request_id if policy else None,'commands':commands,
             'at':__import__('time').time(),'pending':self._pending is not None and not self._pending.done(),
             'cooldown_ms':max(0,self._retry_at-monotonic())*1000}
        try:return original(self,pipe,detail)
        except Exception as exc:
            row['error_type']=type(exc).__name__;row['reason']=str(exc) if str(exc).startswith('bandit_') else 'redis_error'
            raise
        finally:
            row.update(detail);row['wall_ms']=(perf_counter()-started)*1000
            events.put_nowait(row)
    BanditStore._execute=measured
