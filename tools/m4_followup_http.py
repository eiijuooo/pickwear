"""Follow-up checks; historical M4 reports and production dependencies untouched."""
import json
import time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import m4_http_audit as audit

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'evaluation/reports/m4_followup/api_audit.json'

def main():
    if REPORT.exists():raise RuntimeError('report_already_exists')
    audit.REPORT=REPORT
    try:
        sample,encoded=audit.healthy()
        audience={}
        for target in ('all','men','women'):
            search,_=audit.call('POST','/api/search',{'query':'셔츠','top_k':12,'target_audience':target})
            personal,_=audit.call('POST','/api/personalized-search',{'user_id':audit.USER,'query':'셔츠','top_k':12,'target_audience':target})
            rec,_=audit.recommendations(audit.USER+'-'+target,target_audience=target)
            audience[target]={'search':search,'personalized':personal,'recommend':rec}
            for name,rows in [('search',search['results']),('personalized',personal['personalized_results']),('recommend',rec['recommendations'])]:
                audit.check('audience_'+target+'_'+name,bool(rows) and (target=='all' or all(r['gender'] in (target,'unisex') for r in rows)))
            audit.check('candidate_scope_'+target,{r['item_id'] for r in personal['personalized_results']}<={r['item_id'] for r in personal['similarity_results']})
        audit.RESULT['audience']=audience
        audit.call('POST','/api/search',{'query':'셔츠','target_audience':'unisex'},422,label='public_unisex_invalid')
        audit.failures(sample,encoded)
        # Start with a successful Redis operation; health does not pre-trip cooldown.
        time.sleep(6)
        audit.recommendations(audit.USER+'-before-fault')
        fault={'samples':[]}
        audit.docker('pause','m4-audit-redis')
        try:
            for i in range(101):
                body,elapsed=audit.recommendations(audit.USER+'-fault-'+str(i))
                fault['samples'].append({'ms':elapsed,'request_id':body['request_id'],'trace':body['trace'],'degraded':body['degraded']})
                audit.check('redis_failure_response_'+str(i),'redis' in body['degraded'] and not body['cache_hit'])
        finally:audit.docker('unpause','m4-audit-redis')
        fault['first_ms']=fault['samples'][0]['ms']
        values=[x['ms'] for x in fault['samples'][1:]]
        fault['sustained']={'n':len(values),'p50_ms':float(np.percentile(values,50)),'p95_ms':float(np.percentile(values,95)),'max_ms':max(values)}
        fault['all_max_ms']=max(x['ms'] for x in fault['samples'])
        time.sleep(6)
        body,elapsed=audit.recommendations(audit.USER+'-recovered')
        fault['recovery']={'ms':elapsed,'body':body}
        audit.check('redis_recovery','redis' not in body['degraded'])
        audit.RESULT['redis_followup']=fault
        audit.RESULT['ai_after']=audit.counters()
        audit.check('actual_provider_call_delta_zero',audit.RESULT['ai_before']==audit.RESULT['ai_after'])
        audit.RESULT['ended_utc']=datetime.now(timezone.utc).isoformat()
        audit.RESULT['passed']=all(audit.RESULT['checks'].values());audit.save()
        print(json.dumps({'passed':audit.RESULT['passed'],'checks':len(audit.RESULT['checks']),'redis_first_ms':fault['first_ms'],'redis_sustained':fault['sustained'],'redis_recovery_ms':elapsed}))
    finally:audit.save();audit.CLIENT.close()

if __name__=='__main__':main()
