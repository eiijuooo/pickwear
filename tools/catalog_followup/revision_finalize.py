"""Reconcile one unchanged approval/ledger across input-only prompt revisions."""
from collections import Counter
from datetime import datetime
import hashlib
import json
import sqlite3
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from common.style_policy import policy
from common.style_reobservation_source import canonical_binding, verify, ENVELOPE
from .audit import OUT, read, save, sha
from .input_revision import DEST

OLD = OUT / 'supplemental-observation'
PROPOSAL = OUT / 'reobservation-proposal'
PHASES = ('observation-continuation', 'observation-pants-continuation',
          'observation-visible-pants', 'observation-precise')
ACCEPTED = ('style_evidence', 'neutral_basic', 'outside_supported')


def collect():
    originals = [json.loads(x) for x in (PROPOSAL/'queue.jsonl').read_text().splitlines()]
    revised = {}
    for file in (DEST/'input-review/revision-queue.jsonl', DEST/'precise-input/queue.jsonl'):
        revised.update({j['job_sha256']: j for j in map(json.loads, file.read_text().splitlines())})
    jobs = {j['job_sha256']: j for j in originals} | revised
    paths = {}
    for folder in [OLD] + [DEST/p for p in PHASES]:
        for file in (folder/'receipts').glob('*.json'):
            raw = read(file)
            if raw['item_id'] in paths:
                raise ValueError('duplicate_generation_receipt')
            paths[raw['item_id']] = (file, jobs[raw['job_sha256']])
    return originals, paths


def envelope(raw, job, original, file):
    proof = {'type': ENVELOPE, 'original_receipt_text': file.read_text(),
             'original_receipt_sha256': sha(file), 'queue_record': job,
             'queue_record_sha256': digest(job), 'execution_policy_sha256': digest(policy()),
             'plan_sha256': sha(PROPOSAL/'plan.json'), 'approval_sha256': sha(PROPOSAL/'approval.json')}
    if job['job_sha256'] != original['job_sha256']:
        proof.update(original_queue_record=original, original_queue_record_sha256=digest(original),
                     original_queue_sha256=sha(PROPOSAL/'queue.jsonl'))
    record = {'status': raw['status'], 'value': raw['value'],
              'binding': canonical_binding(raw, job, digest(policy())), 'provenance': proof}
    verify(record, digest(policy()))
    return record


def main():
    originals, paths = collect()
    prior = read(OLD/'unpublished-observations.json')
    prior_review = read(OLD/'semantic-review.json')
    held = {x['item_id']: x['agent_hold_reasons'] for x in prior_review['rows'] if x['agent_hold_reasons']}
    review = read(DEST/'semantic-review.json')
    held.update({x['item_id']: x['hold_reasons'] for x in review['rows'] if x['hold_reasons']})
    with sqlite3.connect('file:'+str(OLD/'execution.sqlite3')+'?mode=ro', uri=True) as db:
        ledger = {r[0]: dict(zip(('key','status','counts','attempts','reservation','actual'),r))
                  for r in db.execute('SELECT key,status,counts,attempts,reservation,actual FROM jobs')}
    items, sources, rows, counts, tokens = {}, {}, [], Counter(), Counter()
    for original in originals:
        key = original['item_id']; entry = ledger[original['job_sha256']]
        reasons = []; raw = {}; val = {}; file = None; job = original
        if key in paths:
            file, job = paths[key]; raw = read(file)
            validation = file.parent.parent/'validation'/file.name
            val = read(validation)
            reasons = list(dict.fromkeys(val.get('issues',[]) + val.get('content_holds',[]) + held.get(key,[])))
        if not entry['attempts']:
            state = 'unattempted'
        elif raw.get('status') != 'ok' or not val.get('schema_pass'):
            state = 'api_parse_contract_failure'
        elif reasons or val.get('publication') == 'hold':
            state = 'content_hold'
        else:
            state = val['classification']['state']
        counts[state] += 1
        if raw:
            assert raw['binding'] == job['binding'] and raw['item_id'] == key
            assert raw['actual_usd'] == entry['actual'] <= entry['reservation']
            for field, n in raw.get('usage',{}).items():
                if isinstance(n,(int,float)): tokens[field] += n
        rows.append({'item_id':key,'original_job_sha256':original['job_sha256'],
            'request_job_sha256':job['job_sha256'],'state':state,'automatic_stage':entry['status'],
            'issues':reasons,'attempts':entry['attempts'],'count_token_requests':entry['counts'],
            'known_actual_usd':entry['actual'],'unknown_reserved_usd':entry['reservation'] if entry['actual'] is None else 0,
            'receipt_path':str(file.relative_to(DEST.parents[1])) if file else None,
            'raw_receipt_sha256':sha(file) if file else None,'human_reviewed':False,'published':False})
        if state not in ACCEPTED: continue
        if key in prior['items']:
            items[key] = prior['items'][key]
            sources[items[key]['raw_sha256']] = prior['source_records'][items[key]['raw_sha256']]
            continue
        record = envelope(raw,job,original,file)
        text = json.dumps(record,ensure_ascii=False,sort_keys=True)
        source_sha = hashlib.sha256(text.encode()).hexdigest(); sources[source_sha] = text
        items[key] = {'item_id':key,**val['classification'],'observations':raw['value']['features'],
            'target_observation':raw['value']['target'],'binding':record['binding'],'raw_sha256':source_sha,
            'original_receipt_sha256':sha(file),'validation_sha256':sha(validation),
            'projection':'v6-target-features-checked-r4','validation_version':val['validation_version'],
            'human_status':'unreviewed','publication':'review_candidate','automatic_validation':'passed','hold_reasons':[]}
    attempts = sum(x['attempts'] for x in ledger.values())
    actual = sum(x['actual'] or 0 for x in ledger.values())
    reserved = sum(x['reservation'] for x in ledger.values() if x['actual'] is None)
    assert len(ledger) == len(originals) == 413 and attempts <= 413 and actual+reserved <= 6
    assert all(x['attempts'] <= 1 and x['counts'] <= 1 for x in ledger.values())
    assert all(items[k] == v for k,v in prior['items'].items())
    start = read(DEST/'start-ledger.json')
    runs = [read(f) for p in PHASES for f in sorted((DEST/p/'runs').glob('*.json'))]
    summary = {'at_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), 'approved_targets':413,
        'generation_attempts':attempts,'count_token_requests':sum(x['counts'] for x in ledger.values()),
        'partition':dict(counts),'candidate_count':len(items),'prior_candidates_unchanged':len(prior['items']),
        'new_candidate_count':len(items)-len(prior['items']),'new_published':0,'human_review_count':0,
        'known_token_price_cost_usd':actual,'unknown_or_inflight_reserved_usd':reserved,'remaining_cap_usd':6-actual-reserved,
        'usage_tokens':dict(tokens),'current_task_generation_attempts':attempts-189,
        'current_task_count_requests':sum(x['counts'] for x in ledger.values())-189,
        'current_task_token_price_cost_usd':actual-0.2669075,
        'start_ledger_sha256':sha(DEST/'start-ledger.json'),'end_ledger_sha256':sha(OLD/'execution.sqlite3'),
        'prior_189_receipts_unchanged':all(sha(OLD/'receipts'/k)==v for k,v in read(DEST/'observation-continuation/execution-manifest.json')['original_receipts'].items()),
        'new_embeddings':0,'automatic_retries':0,'duplicate_attempts':0,'customer_search_provider_calls':0,
        'rate_limit_events':max((len(r['rate_events']) for r in runs),default=0),
        'provider_execution_seconds_this_task':sum(r['elapsed_seconds'] for r in runs),
        'current_task_started_at':min(r['started_at'] for r in runs),'current_task_finished_at':max(r['finished_at'] for r in runs),
        'complete_all_413':attempts==413,'all_structure_success_is_accuracy':False,
        'publication_gate':'blocked_full_price_feed_unavailable','operating_changed':False}
    assert summary['prior_189_receipts_unchanged'] and reserved == 0
    save(DEST/'label-summary.json',summary)
    save(DEST/'unpublished-observations.json',{'scope':'supplemental_unpublished_candidates','approved':False,
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),'items':items,'source_records':sources,
        'held':{r['item_id']:r for r in rows if r['state'] not in ACCEPTED}})
    save(DEST/'reconciliation.json',{'rows':rows,'original_queue_sha256':sha(PROPOSAL/'queue.jsonl'),
        'cost_and_count_guard_passed':True,'new_human_reviews':0})
    print(json.dumps(summary,ensure_ascii=False))


if __name__ == '__main__': main()
