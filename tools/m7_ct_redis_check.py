"""Actual Lua and restart semantics in a unique test namespace, no real events."""
import json
from uuid import uuid4
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
from ct_pipeline.monitor import Monitor
from ct_pipeline.eval_runner import run


class Client:
    count=9999
    def call(self,path):return {'status':200,'body':{'event_total':self.count,'latency':{}}}


def main():
    bandit=BanditStore.from_env();bandit.prefix='m7-ct-test:'+uuid4().hex+':'
    state=RedisState(bandit);client=Client();m=Monitor(state,client)
    a=m.tick(False);client.count=10000;b=m.tick(False)
    second=Monitor(state,client);c=second.tick(False)
    assert a['crossed_intervals']==0 and b['crossed_intervals']==1 and c['crossed_intervals']==0
    assert state.get('ct:model_version')==1 and state.get('ct:eval_state')['reason']=='CT_RUN_EVAL=0'
    # Lock is checked before spawning any workers. No deleting other owners' locks.
    state.set('ct:eval_lock','other-owner',60)
    locked=run('m6',state);assert locked['reason']=='evaluation_already_running'
    assert state.get('ct:last_eval') is None
    m.executor.shutdown();second.executor.shutdown()
    print(json.dumps({'namespace':state.prefix,'boundary':[a,b,c],'lock':locked,'last_eval':None}))
if __name__=='__main__':main()
