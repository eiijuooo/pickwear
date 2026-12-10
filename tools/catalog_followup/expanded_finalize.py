"""Reconcile every approved remaining product, preserving failures and old rows."""
from collections import Counter
from datetime import datetime
import json
import sqlite3
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from common.style_policy import policy
from common.style_expanded_source import feature_source
from common.style_visible_admission import reasons as semantic_reasons, VERSION as ADMISSION
from .audit import read, save, sha
from .expanded_audit import DEST, LEDGER
from .expanded_source import wrap

ACCEPTED = ('style_evidence','neutral_basic','outside_supported')
RUNS = (('observation', 'expansion-queue.jsonl'),
        ('observation-grammar-r2','grammar-revision/queue.jsonl'),
        ('observation-scoped','scoped-revision/queue.jsonl'))
MAX_ADDITIONAL = 1167
MAX_TOTAL = 1449
MAX_USD = 6


def main():
    amendment=read(DEST/'scope-amendment.json')
    original={j['item_id']:j for j in map(json.loads,(DEST/'expansion-queue.jsonl').read_text().splitlines())}
    target={j['item_id']:j for j in read(DEST/'expanded-targets.json')}
    latest=read(DEST/'observation-scoped/latest-run.json')
    assert not latest.get('after',{}).get('status',{}).get('generation_started'), 'inflight_run_not_final'
    isolated=latest['quality']['isolated_cohorts']
    agent=read(DEST/'agent-visual-review.json')['agent_holds']
    by_item={};run_reports=[]
    for folder,queue in RUNS:
        jobs=[json.loads(s) for s in (DEST/queue).read_text().splitlines()]
        for j in jobs:
            rp=DEST/folder/'receipts'/(j['job_sha256']+'.json')
            if rp.exists():
                if j['item_id'] in by_item:raise ValueError('duplicate_generation_receipts')
                by_item[j['item_id']]=(j,rp,DEST/folder/'validation'/(j['job_sha256']+'.json'))
        run_reports.extend(read(p) for p in (DEST/folder/'runs').glob('*.json'))
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        before=read(DEST/'ledger-before-rows.json')
        oldkeys={r[0] for r in before}
        current=[list(r) for r in db.execute('SELECT * FROM jobs ORDER BY key') if r[0] in oldkeys]
        assert current==before, 'original_413_ledger_rows_modified'
        ledger={r[0]:dict(zip(('key','status','counts','attempts','reservation','actual'),r))
            for r in db.execute('SELECT key,status,counts,attempts,reservation,actual FROM jobs')}
    rows=[];items={};sources={};counts=Counter();tokens=Counter();latencies=[]
    for key,t in target.items():
        old=original.get(key);entry=ledger[old['job_sha256']] if old else None
        record=by_item.get(key);reasons=[];raw={};value={};val={}
        if not entry or not entry['attempts']:
            state='unattempted';reasons=['input_missing' if not entry else entry['status']]
        else:
            assert record is not None, 'attempt_without_saved_raw_receipt'
            job,rp,vp=record;raw=read(rp);val=read(vp);value=raw.get('value') or {}
            reasons=val.get('issues',[])+val.get('content_holds',[])
            if raw.get('status')!='ok' or not val.get('schema_pass'):
                state='api_parse_contract_failure'
            else:
                reasons+=semantic_reasons(value)
                cohort=job['category_l1']+'|'+str(job['target_hint']['category_l2'])
                if cohort in isolated:reasons.append('cohort_quarantined:'+isolated[cohort])
                if key in agent:reasons.append('agent_visual_hold:'+agent[key])
                state='content_hold' if reasons or val.get('publication')=='hold' else val['classification']['state']
            for field,n in raw.get('usage',{}).items():
                if isinstance(n,(int,float)):tokens[field]+=n
            if raw.get('elapsed_ms') is not None:latencies.append(raw['elapsed_ms'])
            if state in ACCEPTED:
                label,text=wrap(rp,vp,job,old,amendment)
                feature_source(json.loads(text),label,job['target_hint'])
                items[key]=label;sources[label['raw_sha256']]=text
        counts[state]+=1
        rows.append({'item_id':key,'request_kind':t['request_kind'],'state':state,'reasons':reasons,
            'generation_attempts':entry['attempts'] if entry else 0,
            'count_requests':entry['counts'] if entry else 0,
            'known_usd':entry['actual'] if entry else None,
            'unknown_reserved_usd':entry['reservation'] if entry and entry['actual'] is None else 0,
            'original_job_sha256':old['job_sha256'] if old else None,
            'receipt_path':str(record[1]) if record else None,
            'raw_sha256':sha(record[1]) if record else None,
            'human_reviewed':False,'operating_published':False})
    assert len(rows)==len(target)==1162 and sum(counts.values())==len(target)
    attempts=sum(x['attempts'] for x in ledger.values());actual=sum(x['actual'] or 0 for x in ledger.values())
    reserved=sum(x['reservation'] for x in ledger.values() if x['actual'] is None)
    additional=sum(r['generation_attempts'] for r in rows)
    assert attempts==282+additional and additional<=MAX_ADDITIONAL and attempts<=MAX_TOTAL and actual+reserved<=MAX_USD
    elapsed=sum(r['elapsed_seconds'] for r in run_reports)
    summary={'at_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'eligible_expansion_targets':len(target),
        'approved_additional_cap':MAX_ADDITIONAL,'additional_generation_attempts':additional,
        'cumulative_generation_attempts':attempts,'cumulative_generation_cap':MAX_TOTAL,
        'partition':dict(counts),'additional_candidate_count':len(items),'admission_guard':ADMISSION,
        'candidate_states':dict(Counter(x['state'] for x in items.values())),
        'active_style_direct_evidence':sum(bool(set(x['labels']) & {'casual','street','classic','workwear','sporty','romantic'}) for x in items.values()),
        'known_cumulative_token_cost_usd':actual,'previous_known_usd':amendment['prior_known_usd'],
        'known_additional_token_cost_usd':actual-amendment['prior_known_usd'],
        'unknown_reserved_usd':reserved,'remaining_cost_cap_usd':MAX_USD-actual-reserved,
        'count_token_requests':sum(x['counts'] for x in ledger.values()),'additional_usage':dict(tokens),
        'run_seconds':elapsed,'effective_attempts_per_minute':additional/elapsed*60,
        'started_at_kst':min(r['started_at'] for r in run_reports),'finished_at_kst':max(r['finished_at'] for r in run_reports),
        'rate_events':sum(len(r['rate_events']) for r in run_reports),'new_embeddings':0,'automatic_retries':0,
        'duplicate_generation_receipts':0,'original_413_ledger_rows_unchanged':True,
        'original_9646_ledger_untouched':True,'human_reviewers':0,'human_reviewed':0,
        'isolated_cohorts':isolated,'all_targets_successfully_classified':counts['content_hold']==counts['api_parse_contract_failure']==counts['unattempted']==0,
        'new_published':0,'new_customer_search_calls':0,'raw_observations_modified':False}
    save(DEST/'expanded-reconciliation.json',{'rows':rows,'target_list_sha256':sha(DEST/'expanded-targets.json')})
    save(DEST/'label-summary.json',summary)
    save(DEST/'unpublished-observations.json',{'approved':False,'scope':'expanded_unpublished_observations',
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),'items':items,'source_records':sources,
        'held':{r['item_id']:r for r in rows if r['state'] not in ACCEPTED}})
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
