"""Real unreachable dependencies, isolated CT state; no production outage injection."""
import json
from uuid import uuid4
import redis
from common.operator_client import OperatorClient
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
from ct_pipeline.monitor import Monitor


def main():
    bandit=BanditStore.from_env();bandit.prefix='m7-fault:'+uuid4().hex+':'
    api=Monitor(RedisState(bandit),OperatorClient('http://127.0.0.1:1'))
    a=api.tick();api.executor.shutdown();api.client.close()
    bad=RedisState(BanditStore(redis.Redis(host='127.0.0.1',port=1,socket_connect_timeout=.25,socket_timeout=.25),bandit.prefix))
    state=Monitor(bad,OperatorClient());b=state.tick();state.executor.shutdown();state.client.close()
    assert a['status']=='unconfirmed' and a['reason']=='metrics_unavailable'
    assert b['status']=='unconfirmed' and b['reason']=='redis_unavailable_not_saved'
    print(json.dumps({'api_outage':a,'redis_outage':b}))
if __name__=='__main__':main()
