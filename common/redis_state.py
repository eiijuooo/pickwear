"""Shared bounded Redis access, reusing the M3 connection deadline."""
import json
import redis
from rec_models.bandit_store import BanditStore


class StateUnavailable(RuntimeError):pass


class RedisState:
    def __init__(self,bandit=None):
        self.bandit=bandit or BanditStore.from_env()
        self.prefix=self.bandit.prefix
    def key(self,key):return self.prefix+key
    def run(self,build):
        try:
            pipe=self.bandit.client.pipeline(transaction=True)
            build(pipe)
            return self.bandit._execute(pipe)
        except (redis.RedisError,ValueError,TypeError,AttributeError):
            raise StateUnavailable("redis_unavailable") from None
    def get(self,key):
        raw=self.run(lambda p:p.get(self.key(key)))[0]
        return json.loads(raw) if raw is not None else None
    def set(self,key,value,ttl):
        self.run(lambda p:p.set(self.key(key),json.dumps(value,ensure_ascii=False),ex=ttl))
    def eval(self,script,keys,args):
        return self.run(lambda p:p.eval(script,len(keys),*[self.key(k) for k in keys],*args))[0]
    def increment(self,key):self.run(lambda p:p.incr(self.key(key)))
