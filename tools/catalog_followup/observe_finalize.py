"""Reconcile the bounded supplemental ledger and emit unpublished observations."""
from collections import Counter
from datetime import datetime
import json
import sqlite3
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from common.style_policy import policy
from common.style_reobservation_source import canonical_binding, verify, ENVELOPE
from .audit import OUT, read, save, sha

RUN=OUT/'supplemental-observation'
PROPOSAL=OUT/'reobservation-proposal'


def main():
    jobs=[json.loads(x) for x in (PROPOSAL/'queue.jsonl').read_text().splitlines()]
    plan=read(PROPOSAL/'plan.json');review=read(RUN/'semantic-review.json')
    held={x['item_id']:x['agent_hold_reasons'] for x in review['rows'] if x['agent_hold_reasons']}
    with sqlite3.connect('file:'+str(RUN/'execution.sqlite3')+'?mode=ro',uri=True) as db:
        ledger={r[0]:dict(zip(('key','status','counts','attempts','reservation','actual'),r))
                for r in db.execute('SELECT key,status,counts,attempts,reservation,actual FROM jobs')}
    counts=Counter();tokens=Counter();models=Counter();rows=[];items={};sources={};receipt_hashes={}
    for job in jobs:
        key=job['item_id'];entry=ledger[job['job_sha256']]
        path=RUN/'receipts'/(job['job_sha256']+'.json')
        vp=RUN/'validation'/(job['job_sha256']+'.json')
        raw=read(path) if path.exists() else {};val=read(vp) if vp.exists() else {}
        reasons=val.get('issues',[])+val.get('content_holds',[])+held.get(key,[])
        if not entry['attempts']:state='unattempted'
        elif raw.get('status')!='ok' or not val.get('schema_pass'):state='api_parse_contract_failure'
        elif reasons or val.get('publication')=='hold':state='content_hold'
        else:state=val['classification']['state']
        counts[state]+=1
        if raw:
            assert raw['binding']==job['binding'] and raw['item_id']==key
            assert raw['actual_usd']==entry['actual'] and entry['actual']<=entry['reservation']
            receipt_hashes[path.name]=sha(path);models[raw.get('response_model')]+=1
            for field,n in raw.get('usage',{}).items():
                if isinstance(n,(int,float)):tokens[field]+=n
        rows.append({'item_id':key,'job_sha256':job['job_sha256'],'state':state,
            'automatic_stage':entry['status'],'issues':reasons,'attempts':entry['attempts'],
            'known_actual_usd':entry['actual'],'unknown_reserved_usd':entry['reservation'] if entry['actual'] is None else 0,
            'raw_receipt_sha256':receipt_hashes.get(path.name),'human_reviewed':False,'published':False})
        if state not in ('style_evidence','neutral_basic','outside_supported'):continue
        original=path.read_text()
        envelope={'status':raw['status'],'value':raw['value'],
            'binding':canonical_binding(raw,job,digest(policy())),
            'provenance':{'type':ENVELOPE,'original_receipt_text':original,'original_receipt_sha256':sha(path),
                'queue_record':job,'queue_record_sha256':digest(job),'execution_policy_sha256':digest(policy()),
                'plan_sha256':sha(PROPOSAL/'plan.json'),'approval_sha256':sha(PROPOSAL/'approval.json')}}
        verify(envelope,digest(policy()))
        text=json.dumps(envelope,ensure_ascii=False,sort_keys=True);raw_sha=__import__('hashlib').sha256(text.encode()).hexdigest()
        sources[raw_sha]=text
        items[key]={'item_id':key,**val['classification'],'observations':raw['value']['features'],
            'target_observation':raw['value']['target'],'binding':envelope['binding'],'raw_sha256':raw_sha,
            'original_receipt_sha256':sha(path),'validation_sha256':sha(vp),
            'projection':'v6-target-features-checked-r4','validation_version':val['validation_version'],
            'human_status':'unreviewed','publication':'review_candidate','automatic_validation':'passed','hold_reasons':[]}
    attempts=sum(x['attempts'] for x in ledger.values());actual=sum(x['actual'] or 0 for x in ledger.values())
    reserved=sum(x['reservation'] for x in ledger.values() if x['actual'] is None)
    assert len(ledger)==len(jobs)==413 and attempts<=413 and actual+reserved<=6
    assert all(x['attempts']<=1 and x['counts']<=1 for x in ledger.values())
    runs=[read(f) for f in sorted((RUN/'runs').glob('*.json'))];elapsed=sum(x['elapsed_seconds'] for x in runs)
    summary={'at_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'approved_targets':413,
        'generation_attempts':attempts,'count_token_requests':sum(x['counts'] for x in ledger.values()),
        'partition':dict(counts),'candidate_count':len(items),'new_published':0,'new_human_review_count':0,
        'api_failures':counts['api_parse_contract_failure'],'rate_events':sum(len(x['rate_events']) for x in runs),
        'known_token_price_cost_usd':actual,'unknown_or_inflight_reserved_usd':reserved,'remaining_cap_usd':6-actual-reserved,
        'usage_tokens':dict(tokens),'response_models':dict(models),'provider_execution_seconds':elapsed,
        'effective_attempts_per_minute':attempts/elapsed*60,'started_at_kst':runs[0]['started_at'],
        'finished_at_kst':runs[-1]['finished_at'],'new_embeddings':0,'retries':0,'duplicate_attempts':0,
        'all_413_attempted':attempts==413,'automatic_structure_success_is_accuracy':False,
        'prior_9646_ledger_reused_or_reset':False,'new_customer_search_calls':0,
        'stop_reason':'224 inputs deferred; repeated feature and visibility boundaries isolated; no further automatic calls',
        'old_operating_labels_preserved':True,'candidate_items_require_final_scope_approval':True}
    save(RUN/'final-summary.json',summary)
    save(RUN/'unpublished-observations.json',{'scope':'supplemental_unpublished_candidates','approved':False,
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),'items':items,'source_records':sources,
        'held':{r['item_id']:r for r in rows if r['state'] not in ('style_evidence','neutral_basic','outside_supported')}})
    save(RUN/'reconciliation.json',{'rows':rows,'receipt_sha256':receipt_hashes,
        'original_queue_sha256':sha(PROPOSAL/'queue.jsonl'),'cost_and_count_guard_passed':True})
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
