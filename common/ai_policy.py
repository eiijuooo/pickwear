"""Explicit request permission, shared call cap and wall-clock deadline."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass,field
from threading import Event
import time
from common.photo_search_policy import PHOTO_SEARCH_SECONDS, PHOTO_SEARCH_MAX_CALLS

SEARCH_SECONDS=3.0
SEARCH_RESERVE_SECONDS=0.6
SEARCH_MAX_CALLS=3
GENERATION_SECONDS=5.0


@dataclass
class AIPolicy:
    request_id:str
    allowed:frozenset
    deadline:float
    max_calls:int=0
    reserve_seconds:float=0.0
    records:list=field(default_factory=list)
    cancelled:Event=field(default_factory=Event)
    member_id:str|None=None
    def remaining(self):return 0.0 if self.cancelled.is_set() else max(0.0,self.deadline-time.time()-self.reserve_seconds)


CURRENT=ContextVar("ai_policy",default=None)


@contextmanager
def request_policy(policy):
    token=CURRENT.set(policy)
    try:yield policy
    finally:CURRENT.reset(token)


def search_policy(request_id,deadline=None,allowed=True,*,photo=False):
    seconds = PHOTO_SEARCH_SECONDS if photo else SEARCH_SECONDS
    calls = PHOTO_SEARCH_MAX_CALLS if photo else SEARCH_MAX_CALLS
    return AIPolicy(request_id,frozenset(("A3","A4")) if allowed else frozenset(),
                    min(deadline or time.time()+seconds,time.time()+seconds),
                    calls,SEARCH_RESERVE_SECONDS)
