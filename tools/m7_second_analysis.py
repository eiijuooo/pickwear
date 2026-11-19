"""Supplement historical evidence; never rewrite original incomplete ledgers."""
import json
from pathlib import Path
from collections import defaultdict
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from evaluation.request_accounting import request_counts
DEST=ROOT/'evaluation/reports/m7_followup2'
def save(name,value):
    with (DEST/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def main():
    history={}
    for name in ('quiet_before','normal_before','quiet_after','normal_after'):
        groups=defaultdict(list)
        with (ROOT/'evaluation/reports/m7_followup'/name/'http.jsonl').open(encoding='utf-8') as f:
            for line in f:
                r=json.loads(line)
                if r['phase']=='latency':groups[r['path']].append(r)
        report={}
        for path in ('/api/recommend','/api/search','/api/personalized-search','/api/budget-set','/api/outfit/swap'):
            rows=groups[path];counts=request_counts(rows)
            counts['attempts_lower_bound']=counts.pop('attempts')
            counts.update(planned_samples=100,received_samples=len(rows),completed_100=len(rows)==100,missing_ledger_attempts=None,
                scope='legacy response-only ledger; no attempt log; unknowns are not zero')
            if name=='normal_before' and path=='/api/budget-set':
                counts.update(attempts_lower_bound=len(rows)+1,known_unlogged_transport_timeouts=1,
                    missing_request_id=None,missing_started_at=None,missing_ended_at=None,missing_elapsed_ms=None,
                    external_evidence='m7_followup/normal_before/failure_observation.json')
            counts['failed_attempts_lower_bound']=counts['failed_completed_requests']+counts.get('known_unlogged_transport_timeouts',0)
            slow=max(rows,key=lambda r:r['ms']) if rows else None
            report[path]={'counts':counts,'slowest':{'ms':slow['ms'],'request_id':slow['body']['request_id'],'trace':slow['body']['trace'],'degraded':slow['body'].get('degraded')} if slow else None}
        history[name]=report
    save('historical_supplement.json',history)
    profiles={}
    for file in (DEST/'profile').glob('*.profile.jsonl'):
        rows=[json.loads(l) for l in file.read_text().splitlines()];groups=defaultdict(list)
        for r in rows:groups[(r['kind'],r.get('stage',''))].append(r)
        entries=[]
        for (kind,stage),rs in groups.items():
            largest=max(rs,key=lambda r:r.get('wall_ms',0))
            entries.append({'kind':kind,'stage':stage,'n':len(rs),'max_wall_row':largest,
                'max_thread_cpu_ms':max((r.get('thread_cpu_ms',0) for r in rs),default=0),
                'max_queue_ms':max((r.get('queue_ms',0) for r in rs),default=0),
                'max_runqueue_wait_ms':max((r.get('runqueue_wait_ms') or 0 for r in rs),default=0),
                'max_loop_lag_ms':max((r.get('event_loop_lag_max_ms',0) for r in rs),default=0)})
        profiles[file.name]={'groups':entries,'request_links':[r for r in rows if r['kind']=='request']}
    save('profile_analysis.json',{'scope':'diagnostic overhead; nested/parallel spans must not be summed',
        'files':profiles,'file_io_wait':'not separately isolated from scheduler/GIL and profiler append writes; unconfirmed',
        'historical_3s_cause':'not reproduced; old traces have no thread CPU or scheduler counters'})
    print('historical supplement and profile analysis saved')
if __name__=='__main__':main()
