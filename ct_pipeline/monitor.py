"""Durable event intervals and observation alerts; never trains or republishes."""
import json,os,time,signal
import tempfile
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from common.redis_state import RedisState,StateUnavailable
from common.operator_client import OperatorClient
from ct_pipeline.rules import alerts,EVENT_INTERVAL
from ct_pipeline.eval_runner import run

INTERVAL=60
KEEP_ALERTS=100
STATE_TTL=365*24*3600
HEARTBEAT=Path(tempfile.gettempdir())/'ct-heartbeat'
ADVANCE="""
local last=tonumber(redis.call('GET',KEYS[1]) or '0')
local current=tonumber(ARGV[1]);local size=tonumber(ARGV[2])
redis.call('SET',KEYS[3],current)
if current<last then return -1 end
local n=math.floor((current-last)/size)
if n>0 then redis.call('SET',KEYS[1],last+n*size);redis.call('INCRBY',KEYS[2],n) end
return n
"""


class Monitor:
    def __init__(self,state=None,client=None,evaluator=run):
        self.state=state or RedisState();self.client=client or OperatorClient();self.evaluator=evaluator
        self.executor=ThreadPoolExecutor(max_workers=1);self.future=None
    def tick(self,run_eval=False):
        now=datetime.now(timezone.utc).isoformat()
        health=self.client.call('/health');observed=self.client.call('/api/admin/stats')
        record={'at':now,'health':health['body'],'observation_status':observed['status'],'run_eval':run_eval,
                'evaluation':'not_triggered' if run_eval else 'not_executed_CT_RUN_EVAL_0'}
        if self.future is not None and self.future.done():
            try:record['evaluation_result']=self.future.result()
            except Exception as error:record['evaluation_result']={'status':'unconfirmed','reason':type(error).__name__}
            self.future=None
        if observed['status']!=200:
            record.update(status='unconfirmed',reason='metrics_unavailable')
        else:
            data=observed['body'];record['alerts']=alerts(data)
            try:
                count=self.state.eval(ADVANCE,['ct:last_retrain_count','ct:model_version','ct:event_count'],[data['event_total'],EVENT_INTERVAL])
                record.update(status='observed',crossed_intervals=count)
                if count<0:record.update(status='unconfirmed',reason='event_counter_regressed')
                for alert in record['alerts']:
                    self.state.run(lambda p:p.lpush(self.state.key('ct:alerts'),json.dumps({'at':now,**alert})).ltrim(self.state.key('ct:alerts'),0,KEEP_ALERTS-1))
                if count>0:
                    if run_eval and (self.future is None or self.future.done()):
                        self.future=self.executor.submit(self.evaluator,'m6',self.state)
                        record['evaluation']='scheduled'
                    else:
                        record['evaluation']='skipped_disabled' if not run_eval else 'skipped_running'
                        if not run_eval:self.state.set('ct:eval_state',{'status':'not_executed','reason':'CT_RUN_EVAL=0','at':now},STATE_TTL)
            except StateUnavailable:record.update(status='unconfirmed',reason='redis_unavailable')
        try:self.state.set('ct:last_check',record,STATE_TTL)
        except StateUnavailable:record.update(status='unconfirmed',reason='redis_unavailable_not_saved')
        return record


def main():
    monitor=Monitor();stopping=False
    def stop(*_):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    interval=float(os.environ.get('CT_INTERVAL_SEC',INTERVAL))
    if interval<=0:raise ValueError('invalid_interval')
    while not stopping:
        print(json.dumps(monitor.tick(os.environ.get('CT_RUN_EVAL','0')=='1'),ensure_ascii=False),flush=True)
        HEARTBEAT.touch()
        until=time.monotonic()+interval
        while not stopping and time.monotonic()<until:time.sleep(min(1,until-time.monotonic()) if until>time.monotonic() else 0)
    monitor.executor.shutdown(wait=True);monitor.client.close()
if __name__=='__main__':main()
