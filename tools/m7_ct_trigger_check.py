"""Full CT_RUN_EVAL=1 path using an explicit synthetic threshold snapshot."""
import json
from uuid import uuid4
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
from ct_pipeline.monitor import Monitor


class ThresholdFixture:
    def call(self,path):return {'status':200,'body':{'event_total':10000,'latency':{}}}


def main():
    bandit=BanditStore.from_env();bandit.prefix='m7-trigger-test:'+uuid4().hex+':'
    state=RedisState(bandit);monitor=Monitor(state,ThresholdFixture())
    first=monitor.tick(True)
    assert first['evaluation']=='scheduled'
    result=monitor.future.result(timeout=1900)
    assert result['status']=='completed'
    restarted=Monitor(state,ThresholdFixture());again=restarted.tick(True)
    assert again['crossed_intervals']==0 and restarted.future is None
    assert state.get('ct:last_eval')['run_id']==result['run_id']
    monitor.executor.shutdown();restarted.executor.shutdown()
    print(json.dumps({'fixture':'synthetic threshold only; no production events inserted','namespace':state.prefix,
                      'first':first,'real_evaluation':result,'restart':again,'last_eval':state.get('ct:last_eval')}))
if __name__=='__main__':main()
