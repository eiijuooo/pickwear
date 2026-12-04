"""Extra HTTP conditions: response cache hit and fresh/reused preview snapshot."""
import argparse,json,os
from pathlib import Path
from dotenv import dotenv_values
from evaluation.collector import Collector,write_json
from evaluation.metrics import latency,ai_delta
from evaluation.request_accounting import request_counts
SAMPLES=100
WARMUP=5

def main():
 p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);args=p.parse_args()
 if Path(args.run_id).name!=args.run_id:raise ValueError('invalid run id')
 root=Path(__file__).resolve().parents[1];folder=root/'evaluation/reports'/args.run_id;folder.mkdir(exist_ok=False)
 version=(root/'data/index/current').read_text().strip()
 token=dotenv_values(os.environ.get('SETTINGS_FILE',root/'.env')).get('ADMIN_TOKEN')
 c=Collector(folder,version,os.environ['EVAL_GATEWAY'],os.environ['EVAL_SEARCH'],os.environ['EVAL_REC'],os.environ['EVAL_REDIS'],os.environ['EVAL_NAMESPACE'],token)
 try:
  c.check_off();before=c.counters();conditions={}
  for condition in ('recommend_hit','preview_fresh','preview_reuse'):
   rows=[];first=None;snapshot=None
   for i in range(1+WARMUP+SAMPLES):
    if condition=='recommend_hit':
     path='/api/recommend';method='GET';body={'user_id':args.run_id+'-cached','top_n':50}
    else:
     path='/api/admin/recommend-preview';method='POST';body={'preview_id':args.run_id+'-'+condition,'top_n':50,'refresh_snapshot':condition=='preview_fresh'}
     if snapshot and condition=='preview_reuse':body['snapshot_id']=snapshot
    r=c.call('gateway',path,body,method,phase='first' if i==0 else 'warmup' if i<=WARMUP else 'latency',allow_failure=True)
    if i==0:first=r
    if r['status']==200 and 'snapshot' in r['body']:snapshot=r['body']['snapshot']['snapshot_id']
    rows.append(r)
   samples=rows[1+WARMUP:];target=200 if condition=='recommend_hit' else None
   summary=latency(samples,target) if target is not None else latency(samples,float('inf'))
   if target is None:summary.update(target=None,status='measured')
   summary.update(first_request=first,warmup=rows[1:1+WARMUP],accounting=request_counts(samples,samples),response_cache_hits=sum(r['body'].get('cache_hit') is True for r in samples),snapshot_ids=len({r['body'].get('snapshot',{}).get('snapshot_id') for r in samples}))
   conditions[condition]=summary
   print(condition,summary['p95_ms'],flush=True)
  after=c.counters();calls=ai_delta(before['values'],after['values'],c.requests);assert calls['provider_attempts']==0
  write_json(folder/'results.json',{'catalog_version':version,'conditions':conditions,'ai_calls':calls,'scope':'isolated HTTP; fresh and reused snapshot separated; no assigned preview target','concurrency':1})
 finally:c.close()
if __name__=='__main__':main()
