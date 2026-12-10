"""Individual evidence admission; old attempts and cohort failures remain intact."""
from collections import Counter
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import sqlite3
from common.style_recovery_source import feature_source
from common.style_expanded_source import feature_source as old_features
from .audit import read,save,sha
from .expanded_audit import DEST as PRIOR,LEDGER
from .recovery_plan import DEST
from .recovery_source import wrap
from .expanded_source import wrap as old_wrap

RUNS=(('observation','recovery-queue.jsonl'),('observation-grouped','grouped-revision/queue.jsonl'),
      ('observation-evidence','evidence-revision/queue.jsonl'),('observation-linked','linked-revision/queue.jsonl'))
ACCEPTED=('style_evidence','neutral_basic','outside_supported')
AGENT_HOLDS={'6970621':'target.kind says sweat_hoodie while observed garment and knit_structure show knitted upper; no feature repaired',
             '3154969':'asymmetric construction claim not established by the viewed garment image; keep raw for review'}


def main():
    if (DEST/'label-summary.json').exists():raise ValueError('final_summary_already_exists')
    old_jobs={}
    for queue in ('expansion-queue.jsonl','grammar-revision/queue.jsonl','scoped-revision/queue.jsonl'):
        old_jobs.update({j['job_sha256']:j for j in map(json.loads,(PRIOR/queue).read_text().splitlines())})
    original={j['item_id']:j for j in map(json.loads,(PRIOR/'expansion-queue.jsonl').read_text().splitlines())}
    free=read(DEST/'free-revalidation-admitted.json')['rows'];items={};sources={};decisions={}
    visual=read(DEST/'final-visual-holds.json')['holds'] if (DEST/'final-visual-holds.json').exists() else {}
    holds={**AGENT_HOLDS,**visual}
    for row in free:
        key=row['item_id'];rp=Path(row['receipt_path']);job=old_jobs[rp.stem]
        if key in holds:
            decisions[key]={'item_id':key,'state':'content_hold','basis':'free_raw_revalidation_visual_hold',
                'new_generation_attempts':0,'receipt_path':str(rp),'receipt_sha256':sha(rp),
                'reasons':['agent_visual_hold:'+holds[key]],'human_reviewed':False}
            continue
        vp=rp.parent.parent/'validation'/rp.name
        label,text=old_wrap(rp,vp,job,original[key],read(PRIOR/'scope-amendment.json'))
        old_features(json.loads(text),label,job['target_hint'])
        items[key]=label;sources[label['raw_sha256']]=text
        decisions[key]={'item_id':key,'state':label['state'],'basis':'free_individual_raw_revalidation',
            'new_generation_attempts':0,'receipt_path':str(rp),'receipt_sha256':sha(rp),'reasons':[]}
    attempted={};reports=[]
    for run,queue in RUNS:
        jobs={j['job_sha256']:j for j in map(json.loads,(DEST/queue).read_text().splitlines())}
        for rp in (DEST/run/'receipts').glob('*.json'):
            job=jobs[rp.stem];key=job['item_id'];assert key not in attempted
            attempted[key]=(job,rp,rp.parent.parent/'validation'/rp.name)
        reports.extend(read(p) for p in (DEST/run/'runs').glob('*.json'))
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        before=read(DEST/'start-ledger-rows.json');oldkeys={r[0] for r in before}
        after=[list(r) for r in db.execute('SELECT * FROM jobs ORDER BY key') if r[0] in oldkeys]
        assert after==before,'preexisting_ledger_rows_changed'
        states={r[0]:dict(zip(('key','status','counts','attempts','reservation','actual'),r)) for r in
            db.execute('SELECT key,status,counts,attempts,reservation,actual FROM jobs')}
        assert not any(x['status'] in ('generation_started','count_started','claimed','claimed_counted') for x in states.values())
        backup=sqlite3.connect(DEST/'ledger-after.sqlite3');db.backup(backup);backup.close()
    recovery={j['item_id']:j for j in map(json.loads,(DEST/'recovery-queue.jsonl').read_text().splitlines())}
    targets=read(DEST/'approved-targets.json');count=Counter();reason_count=Counter();tokens=Counter()
    for target in targets:
        key=target['item_id']
        if key in decisions:continue
        record=attempted.get(key);entry=states[recovery[key]['job_sha256']] if key in recovery else None
        reasons=[];raw={};state='unattempted'
        if record:
            job,rp,vp=record;raw=read(rp);validation=read(vp)
            reasons=validation.get('issues',[])+validation.get('content_holds',[])
            if raw.get('status')!='ok' or not validation.get('schema_pass'):state='api_parse_contract_failure'
            elif validation.get('publication')=='hold':state='content_hold'
            else:
                try:
                    label,text=wrap(rp,vp,job,read(DEST/'scope-amendment.json'))
                    feature_source(json.loads(text),label,job['target_hint'])
                    if key in holds:raise ValueError('agent_visual_hold:'+holds[key])
                except ValueError as e:state='content_hold';reasons.append(str(e))
                else:
                    state=label['state'];items[key]=label;sources[label['raw_sha256']]=text
            for k,v in raw.get('usage',{}).items():
                if isinstance(v,(float,int)):tokens[k]+=v
        else:reasons=['missing_original_image' if not entry else entry['status']]
        decisions[key]={'item_id':key,'state':state,'basis':'new_observation' if record else 'unattempted',
            'new_generation_attempts':entry['attempts'] if entry else 0,
            'receipt_path':str(record[1]) if record else None,'receipt_sha256':sha(record[1]) if record else None,
            'reasons':sorted(set(reasons)),'prior_state':target['previous_state'],
            'prior_generation_attempts':target['previous_generation_attempts'],'human_reviewed':False}
    for row in decisions.values():count[row['state']]+=1;reason_count.update(row['reasons'])
    n=sum(r['attempts'] for r in states.values());known=sum(r['actual'] or 0 for r in states.values())
    reserve=sum(r['reservation'] for r in states.values() if r['actual'] is None)
    new=n-read(DEST/'scope-amendment.json')['prior_generation_attempts']
    assert len(decisions)==961 and new==len(attempted)<=961 and n<=2210 and known+reserve<=6
    assert len(items)==sum(count[s] for s in ACCEPTED)
    rows=list(decisions.values());elapsed=sum(r['elapsed_seconds'] for r in reports)
    free_admitted=sum(r['basis']=='free_individual_raw_revalidation' for r in rows)
    summary={'at_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'targets':961,
        'free_revalidation_admitted':free_admitted,'additional_generation_attempts':new,'partition':dict(count),
        'free_structural_pass_before_visual':len(free),
        'new_observation_candidates':len(items)-free_admitted,'additional_candidate_count':len(items),
        'candidate_states':dict(Counter(x['state'] for x in items.values())),
        'new_candidate_states':dict(Counter(items[k]['state'] for k in items if k not in {r['item_id'] for r in free})),
        'cumulative_generation_attempts':n,'cumulative_generation_cap':2210,'known_token_cost_usd':known,
        'new_known_token_cost_usd':known-read(DEST/'scope-amendment.json')['prior_known_usd'],
        'unknown_reserved_usd':reserve,'remaining_cost_cap_usd':6-known-reserve,
        'reason_counts_overlap':dict(reason_count),'new_usage':dict(tokens),'provider_run_seconds':elapsed,
        'effective_attempts_per_minute':new/elapsed*60,'rate_events':sum(len(r['rate_events']) for r in reports),
        'contract_stops_preserved':[r['stop_reason'] for r in reports if r['stop_reason']],
        'all_preexisting_ledger_rows_preserved':True,'new_embeddings':0,'automatic_retries':0,
        'new_human_review_count':0,'new_operating_publication':0,'observations_modified':False}
    save(DEST/'reconciliation.json',{'rows':rows})
    save(DEST/'remaining-reasons.json',{'rows':[r for r in rows if r['state'] not in ACCEPTED]})
    save(DEST/'unpublished-observations.json',{'approved':False,'items':items,'source_records':sources,
        'held':{r['item_id']:r for r in rows if r['state'] not in ACCEPTED}})
    save(DEST/'label-summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
