"""Bounded independent interpretation branch; no SDK calls here."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextvars import copy_context
from copy import deepcopy
from threading import BoundedSemaphore
import time

MAX_INTERPRETERS = 4
POOL = ThreadPoolExecutor(max_workers=MAX_INTERPRETERS, thread_name_prefix='search-intent')
SLOTS = BoundedSemaphore(MAX_INTERPRETERS)


def start(policy, operation):
    if policy.remaining() <= 0 or not SLOTS.acquire(blocking=False):
        return None
    context = copy_context()
    def run():
        try:
            if policy.remaining() <= 0:return None
            return context.run(operation)
        finally:SLOTS.release()
    try:
        future = POOL.submit(run)
        # A cancelled queued future never enters run's finally block.
        future.add_done_callback(lambda done: SLOTS.release() if done.cancelled() else None)
        return future
    except Exception:
        SLOTS.release()
        raise


def finish(future, policy):
    if future is None:return None
    try:
        # AI's own cutoff reserves 0.6s; only completion/cleanup may use this
        # enclosing deadline. No provider gets a longer timeout.
        return future.result(timeout=max(0.0,policy.deadline-time.time()))
    except TimeoutError:
        policy.cancelled.set()
        future.cancel()
        return None


def response_records(policy):
    records=deepcopy(policy.records) if policy else []
    for record in records:
        if record['status']=='provider':
            record.update(status='fail',reason='deadline_pending_transport',failure_category='timeout')
    return records
