"""Reduce whole-catalog RESP command/parsing overhead without changing values.

Redis executes this read-only script atomically, like the previous MULTI read.
JSON encoding avoids tens of thousands of Python RESP element callbacks.
Execution wall time includes connection, wire, Redis execution and RESP parsing;
it is deliberately not labelled as pure network or server time.
"""
import json
from time import perf_counter, thread_time
import redis
from rec_models.bandit_store import Snapshot

MILLISECONDS = 1000
FIELDS = ('impressions', 'clicks', 'reward')
READ_SCRIPT = """
local rows = {}
for i = 2, #KEYS do
  rows[i-1] = redis.call('HMGET', KEYS[i], 'impressions', 'clicks', 'reward')
end
return cjson.encode({total=redis.call('GET', KEYS[1]), rows=rows})
"""


def read_catalog_snapshot(store, ids):
    started=perf_counter();cpu=thread_time()
    timing={'item_count':len(ids),'batch_count':1,'client_command_count':1,
            'server_read_count':len(ids)+1}
    result=Snapshot({},available=False,timing=timing)
    try:
        if store.client is None:return result
        keys=[store.key('global:impressions')]+[store.key('item:'+key) for key in ids]
        pipe=store.client.pipeline(transaction=False)
        pipe.eval(READ_SCRIPT,len(keys),*keys)
        timing['batch_build_ms']=(perf_counter()-started)*MILLISECONDS
        values=store._execute(pipe,timing)
        begin=perf_counter()
        payload=json.loads(values[0])
        timing['json_decode_ms']=(perf_counter()-begin)*MILLISECONDS
        begin=perf_counter()
        items={key:{'impressions':int(0 if row[0] is False else row[0]),
                    'clicks':int(0 if row[1] is False else row[1]),
                    'reward':float(0 if row[2] is False else row[2])}
               for key,row in zip(ids,payload['rows'])}
        if len(items)!=len(set(ids)):raise ValueError('snapshot_row_count')
        result=Snapshot(items,int(payload['total'] or 0),timing=timing)
        timing['conversion_ms']=(perf_counter()-begin)*MILLISECONDS
        return result
    except (redis.RedisError,ValueError,TypeError,KeyError,IndexError):
        return result
    finally:
        timing['snapshot_wall_ms']=(perf_counter()-started)*MILLISECONDS
        timing['caller_thread_cpu_ms']=(thread_time()-cpu)*MILLISECONDS
