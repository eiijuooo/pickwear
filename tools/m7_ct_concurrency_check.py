"""Regression for the observed monitor/evaluator shared-executor collision."""
import json,time
from uuid import uuid4
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
from ct_pipeline.monitor import Monitor
from ct_pipeline.eval_runner import worker_state

class Fixture:
    def call(self,path):return {'status':200,'body':{'event_total':10000,'latency':{}}}

def main():
    bandit=BanditStore.from_env();bandit.prefix='m7-concurrency:'+uuid4().hex+':'
    state=RedisState(bandit)
    def evaluate(kind,parent):
        own=worker_state(parent)
        assert own.bandit is not parent.bandit and own.prefix==parent.prefix
        for i in range(20):own.set('ct:test_worker',i,60)
        return {'status':'completed','fixture':True}
    m=Monitor(state,Fixture(),evaluate);result=m.tick(True);m.future.result();m.executor.shutdown()
    assert result['status']=='observed' and state.get('ct:last_check')['status']=='observed'
    assert state.get('ct:test_worker')==19
    print(json.dumps({'monitor':result,'independent_worker_io':True,'test_worker_value':19}))
if __name__=='__main__':main()
