"""One batched read and one batched write per request; no per-product retries."""
import math
import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from threading import Lock
from time import monotonic
from dataclasses import dataclass
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

REDIS_TIMEOUT = 0.25
UCB_WEIGHT = 0.35
REWARDS = {"view":0.05, "click":1.0, "cart":2.0, "purchase":4.0}
RECENT_TTL = 30*24*60*60
RECONNECT_COOLDOWN = 5.0


@dataclass
class Snapshot:
    items: dict
    total: int = 0
    available: bool = True


def ucb_values(snapshot, keys):
    total = max(snapshot.total, sum(int(snapshot.items.get(k,{}).get("impressions",0)) for k in keys))
    result = {}
    for key in keys:
        row = snapshot.items.get(key,{})
        reward, count = float(row.get("reward",0)), int(row.get("impressions",0))
        result[key] = (reward/max(count,1)+UCB_WEIGHT*math.sqrt(math.log(total+1)/(count+1))) if reward > 0 else 0.0
    return result


class BanditStore:
    def __init__(self, client=None, prefix=""):
        self.client, self.prefix = client, prefix
        self._executor = ThreadPoolExecutor(max_workers=1,thread_name_prefix="bandit-io")
        self._lock, self._pending, self._retry_at = Lock(), None, 0.0

    def _execute(self,pipe):
        # socket_connect_timeout does not bound OS DNS resolution. Bound the whole
        # batch too, allowing at most one outstanding operation and no queued retries.
        with self._lock:
            if monotonic() < self._retry_at or self._pending is not None and not self._pending.done():
                pipe.reset()
                raise redis.ConnectionError("bandit_temporarily_unavailable")
            def execute_owned():
                try:
                    return pipe.execute()
                finally:
                    pipe.reset()
            self._pending = self._executor.submit(execute_owned)
            pending = self._pending
        try:
            return pending.result(timeout=REDIS_TIMEOUT)
        except (FutureTimeout,redis.RedisError):
            with self._lock:
                self._retry_at = monotonic()+RECONNECT_COOLDOWN
            raise redis.ConnectionError("bandit_batch_deadline_or_connection_failure") from None

    @classmethod
    def from_env(cls):
        client = redis.Redis.from_url(os.environ.get("REDIS_URL","redis://localhost:6379/0"),
            decode_responses=True, socket_connect_timeout=REDIS_TIMEOUT, socket_timeout=REDIS_TIMEOUT,
            retry=Retry(NoBackoff(),0), retry_on_timeout=False)
        return cls(client, os.environ.get("REDIS_KEY_PREFIX",""))

    def key(self, suffix):
        return self.prefix+"bandit:"+suffix

    def snapshot(self, ids):
        if self.client is None:
            return Snapshot({},available=False)
        try:
            pipe = self.client.pipeline(transaction=True)
            pipe.get(self.key("global:impressions"))
            for key in ids:
                pipe.hgetall(self.key("item:"+key))
            values = self._execute(pipe)
            items = {k:{"impressions":int(v.get("impressions",0)),"clicks":int(v.get("clicks",0)),
                        "reward":float(v.get("reward",0))} for k,v in zip(ids,values[1:])}
            return Snapshot(items,int(values[0] or 0))
        except (redis.RedisError,ValueError,TypeError):
            return Snapshot({},available=False)

    def record_impressions(self, ids, user_id, snapshot):
        if not snapshot.available or self.client is None:
            return False
        if not ids:
            return True
        try:
            pipe = self.client.pipeline(transaction=True)
            for key in ids:
                pipe.hincrby(self.key("item:"+key),"impressions",1)
            pipe.incrby(self.key("global:impressions"),len(ids))
            key = self.key("user:"+user_id+":recent_impressions")
            pipe.lpush(key,*ids)
            pipe.expire(key,RECENT_TTL)
            self._execute(pipe)
            return True
        except redis.RedisError:
            return False

    def record_reward(self, item_id, event):
        """Internal M4 integration hook. No event HTTP endpoint in M3."""
        if event not in REWARDS:
            raise ValueError("unknown_reward_event")
        if self.client is None:
            return False
        try:
            pipe = self.client.pipeline(transaction=True)
            pipe.hincrbyfloat(self.key("item:"+item_id),"reward",REWARDS[event])
            if event == "click":
                pipe.hincrby(self.key("item:"+item_id),"clicks",1)
            self._execute(pipe)
            return True
        except redis.RedisError:
            return False
