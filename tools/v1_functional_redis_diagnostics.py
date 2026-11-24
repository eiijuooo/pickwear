"""Test-only timing. Records command names/count, never keys, payloads or credentials."""
import time
from common.ai_policy import CURRENT
from rec_models.bandit_store import BanditStore


def install(log, role):
    original = BanditStore._execute

    def measured(store, pipe, timing=None):
        started = time.perf_counter()
        policy = CURRENT.get()
        row = {'redis_batch': True, 'request_id': policy.request_id if policy else None,
               'commands': [str(args[0]) for args, _ in pipe.command_stack],
               'pending': store._pending is not None and not store._pending.done(),
               'cooldown_ms': max(0, store._retry_at-time.monotonic())*1000}
        execute = pipe.execute

        def worker(*args, **kwargs):
            begin = time.perf_counter()
            try:
                return execute(*args, **kwargs)
            except Exception as exc:
                row['worker_error_type'] = type(exc).__name__
                raise
            finally:
                row['worker_ms'] = (time.perf_counter()-begin)*1000
                log(role,{'redis_worker_completed':True,'request_id':row['request_id'],
                          'worker_ms':row['worker_ms'],'commands':row['commands'],
                          'error_type':row.get('worker_error_type')})

        pipe.execute = worker
        try:
            return original(store, pipe, timing)
        except Exception as exc:
            row['error_type'] = type(exc).__name__
            # Application-owned messages only; never log a Redis server payload.
            row['gate_reason'] = str(exc) if str(exc).startswith('bandit_') else 'redis_error'
            raise
        finally:
            row['wall_ms'] = (time.perf_counter()-started)*1000
            log(role, row)

    BanditStore._execute = measured
