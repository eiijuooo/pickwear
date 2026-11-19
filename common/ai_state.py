"""Serialize brief ledger/cache batches, never the provider wait.

BanditStore intentionally permits one pending batch per instance. Independent
AI branches must not overlap those batches and report false Redis outages.
"""
from threading import Lock
from common.redis_state import StateUnavailable

STATE_LOCK_SECONDS = 0.25


class SerializedState:
    def __init__(self, state):
        self.raw = state
        self.lock = Lock()

    def __getattr__(self, name):
        value = getattr(self.raw, name)
        if not callable(value):return value
        def call(*args, **kwargs):
            if not self.lock.acquire(timeout=STATE_LOCK_SECONDS):
                raise StateUnavailable('ai_state_busy')
            try:return value(*args, **kwargs)
            finally:self.lock.release()
        return call
