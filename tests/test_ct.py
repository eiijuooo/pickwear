import unittest
from common.redis_state import StateUnavailable
from ct_pipeline.monitor import Monitor


class State:
    def __init__(self):self.last=0;self.version=0;self.saved={}
    def eval(self,script,keys,args):
        current,size=args
        if current<self.last:return -1
        count=(current-self.last)//size;self.last+=count*size;self.version+=count;return count
    def set(self,key,value,ttl):self.saved[key]=value
    def run(self,call):return []


class Client:
    def __init__(self,count=0):self.count=count;self.status=200
    def call(self,path):
        return {'status':self.status,'body':{'event_total':self.count,'latency':{},'cache_hit_rate':{'value':None},'ai_failure_rate':{'value':None}}}


class CTTests(unittest.TestCase):
    def monitor(self,count=0):
        state=State();client=Client(count);calls=[]
        m=Monitor(state,client,lambda *a:calls.append(a) or {'status':'completed'})
        self.addCleanup(m.executor.shutdown);return m,state,client,calls
    def test_boundary_9999_no_advance(self):
        m,s,c,_=self.monitor(9999);self.assertEqual(m.tick()['crossed_intervals'],0);self.assertEqual(s.version,0)
    def test_exact_10000_once_across_restart(self):
        m,s,c,_=self.monitor(10000);self.assertEqual(m.tick()['crossed_intervals'],1)
        other=Monitor(s,c);self.addCleanup(other.executor.shutdown)
        self.assertEqual(other.tick()['crossed_intervals'],0);self.assertEqual(s.version,1)
    def test_multiple_intervals(self):
        m,s,c,_=self.monitor(25000);self.assertEqual(m.tick()['crossed_intervals'],2);self.assertEqual(s.last,20000)
    def test_disabled_not_executed(self):
        m,s,c,calls=self.monitor(10000);m.tick(False)
        self.assertEqual(s.saved['ct:eval_state']['reason'],'CT_RUN_EVAL=0');self.assertEqual(calls,[])
    def test_enabled_schedules_real_contract(self):
        m,s,c,calls=self.monitor(10000);self.assertEqual(m.tick(True)['evaluation'],'scheduled')
        m.future.result();self.assertEqual(calls[0],('m6',s))
    def test_api_failure_not_zero(self):
        m,s,c,_=self.monitor();c.status=503
        self.assertEqual(m.tick()['status'],'unconfirmed');self.assertEqual(s.version,0)
    def test_regression_no_version_reset(self):
        m,s,c,_=self.monitor(10000);m.tick();c.count=0
        self.assertEqual(m.tick()['reason'],'event_counter_regressed');self.assertEqual(s.version,1)
    def test_redis_unavailable_not_saved(self):
        m,s,c,_=self.monitor()
        def fail(*args):raise StateUnavailable()
        s.set=fail;s.eval=fail
        self.assertEqual(m.tick()['reason'],'redis_unavailable_not_saved')
    def test_finished_worker_error_observed_not_success(self):
        from concurrent.futures import Future
        m,s,c,_=self.monitor();m.future=Future();m.future.set_exception(RuntimeError('worker stopped'))
        result=m.tick()
        self.assertEqual(result['evaluation_result']['status'],'unconfirmed')
        self.assertIsNone(m.future)
    def test_eval_worker_has_independent_io_executor(self):
        from common.redis_state import RedisState
        from rec_models.bandit_store import BanditStore
        from ct_pipeline.eval_runner import worker_state
        parent=RedisState(BanditStore(None,'unit:'));own=worker_state(parent)
        self.assertIsNot(parent.bandit,own.bandit);self.assertEqual(parent.prefix,own.prefix)
        parent.bandit._executor.shutdown();own.bandit._executor.shutdown()


if __name__=='__main__':unittest.main()
