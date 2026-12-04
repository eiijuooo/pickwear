"""Full ID partition, provenance-aware reuse and an unapproved paid-run plan."""
import csv
import hashlib
import json
import sqlite3
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
import pyarrow.parquet as pq
from common.style_artifact import digest
from common.style_policy import policy
from tools.style_integration.observation import VERSION as CONTRACT, prompt, schema
from .paths import ROOT, OUT, BASE, LIVE, DATA, VERSION, read, save, sha

INPUT_PRICE, OUTPUT_PRICE = .25, 1.5
MAX_OUTPUT, RESERVED_INPUT = 4096, 40000
PROPOSED_CAP, WORKERS, RPM, TPM = 25.0, 4, 120, 400000
KST = timezone(timedelta(hours=9))
PRICE_URL = 'https://aistudio.google.com/docs/models/gemini-3.1-flash-lite'


def ledger(path):
    with sqlite3.connect('file:'+path.as_posix()+'?mode=ro',uri=True) as db:
        rows=db.execute('SELECT kind,status,reserved,actual,meta FROM calls').fetchall()
    samples=[]
    for kind,status,reserved,actual,meta in rows:
        if kind not in ('generate','retry'):continue
        value=json.loads(meta or '{}')
        if 'usage' in value:samples.append(value)
    return {'path':str(path.relative_to(ROOT)), 'sha256':sha(path),
        'attempts':sum(r[0] in ('generate','retry') for r in rows),
        'retries':sum(r[0]=='retry' for r in rows),
        'count_requests':sum(r[0]=='count' for r in rows),
        'reserved_usd':sum(r[2] or 0 for r in rows),
        'known_actual_usd':sum(r[3] or 0 for r in rows),
        'unknown_generation_usage':sum(r[0] in ('generate','retry') and r[3] is None for r in rows)},samples


def main():
    records=[json.loads(line) for line in (OUT/'decisions.jsonl').read_text(encoding='utf8').splitlines()]
    byid={r['item_id']:r for r in records}
    live=read(LIVE/'catalog/index/v20261203-1800/eligibility.json')
    first=read(ROOT/'output/catalog-cleanup-20261203/isolated-data/index/v20261203-1600/eligibility.json')
    eligible={k for k,r in byid.items() if r['decision']['status']=='eligible'}
    addition=sorted(set(first['eligible'])-eligible)
    live_delta=sorted(set(live['eligible'])-eligible)
    newblocked=[k for k in byid if byid[k]['decision']['status']=='excluded' and
        (k in live['eligible'] or live['blocked'][k]['status']!='excluded')]
    with (OUT/'additional-leggings.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['item_id','name','sub_category_raw','slot','price','reason','removed_since'])
        writer.writeheader()
        for k in addition:
            r=byid[k]['source_row'];writer.writerow({x:r.get(x) for x in ('item_id','name','sub_category_raw','slot','price')}|
                {'reason':byid[k]['decision']['reason'],'removed_since':'operating-v1800' if k in live_delta else 'earlier-r1-audit'})
    delta={'full_count':len(records),'counts':dict(Counter(r['decision']['status'] for r in records)),
        'r1_to_candidate_removed':addition,'r1_categories':dict(Counter(byid[k]['source_row']['sub_category_raw'] for k in addition)),
        'operating_removed':live_delta,'newly_excluded':[{'item_id':k,'before':'eligible' if k in live['eligible'] else live['blocked'][k]['status'],
            'after':byid[k]['decision']} for k in sorted(newblocked)],
        'expected_difference':'7366351 was already review; explicit registered lower tights moves it to excluded, producing 372/358 instead of 371/359',
        'candidate_catalog':VERSION,'operating_catalog':'v20261203-1800'}
    save(OUT/'count-differences.json',delta)
    labels=read(LIVE/'style-label-release.json'); readback=read(OUT/'label-image-readback.json')
    assert len(readback)==len(labels['items']) and all(r['reuse_verified'] for r in readback)
    assert set(labels['items'])<=eligible and set(labels['held'])<=eligible
    source_material=[]
    for raw_hash,raw in labels['source_records'].items():
        assert hashlib.sha256(raw.encode()).hexdigest()==raw_hash
        value=json.loads(raw);binding=value['binding'];key=binding['item_id']
        source_material.append({'item_id':key,'raw_sha256':raw_hash,'contract':binding['contract_version'],
            'policy':binding.get('policy_sha256'),'image_sha256':binding['image_sha256'],
            'status':value['status'],'preserved':True})
    observations=[]
    for file in ROOT.glob('output/*/observations/*.json'):
        value=read(file);binding=value.get('binding',{});key=binding.get('item_id',value.get('item_id'))
        observations.append({'item_id':key,'path':str(file.relative_to(ROOT)),'sha256':sha(file),
            'contract':binding.get('contract_version'),'status':value.get('status'),
            'reuse':'published' if key in labels['items'] else 'preserved_hold' if key in labels['held'] else 'requires_binding_review'})
    assert not [r for r in observations if r['reuse']=='requires_binding_review']
    excluded_from_calls=set(labels['items'])|set(labels['held'])
    assets={r['item_id']:r for r in pq.read_table(BASE/'assets.snapshot.parquet').to_pylist()}
    queue=[]
    for key in sorted(eligible-excluded_from_calls):
        row=byid[key]['source_row']; asset=assets[key]
        binding={'item_id':key,'image_sha256':asset['sha256'],'original_image_sha256':asset['sha256'],
            'input_crop':None,'catalog_version':VERSION,
            'contract_version':CONTRACT,'policy_sha256':digest(policy()),
            'prompt_sha256':hashlib.sha256(prompt(row['category_l1']).encode()).hexdigest()}
        queue.append({'item_id':key,'category_l1':row['category_l1'],'gender':row['gender'],
            'binding':binding,'job_sha256':digest(binding),'image':{k:asset.get(k) for k in
                ('object_key','sha256','content_type','width','height','bytes')},'status':'pending_approval'})
    (OUT/'label-queue.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in queue),encoding='utf8')
    eligible_rows=[byid[k]['source_row'] for k in sorted(eligible)]
    scope={'eligible':len(eligible),'reused_published':len(labels['items']),'preserved_held':len(labels['held']),
        'pending_new_generation':len(queue),'new_generated':0,'new_failed':0,'new_published':0,
        'reuse_states':dict(Counter(r['state'] for r in labels['items'].values())),
        'held_ids':sorted(labels['held']),'held_are_not_approved_or_forced_labels':True,
        'observations':observations,'published_sources':source_material,'image_readback':'label-image-readback.json',
        'no_vector_ids':[r['item_id'] for r in eligible_rows if not r['has_embedding']],
        'no_vectors_are_still_labeling_eligible':True,'image_count_per_job':1,
        'dimensions':dict(Counter(str((q['image']['width'],q['image']['height'])) for q in queue)),
        'by_slot_target':dict(Counter(q['category_l1']+'/'+q['gender'] for q in queue)),
        'full_processing_complete':False,'queue_sha256':sha(OUT/'label-queue.jsonl')}
    save(OUT/'labeling-scope.json',scope)
    stats,samples=ledger(ROOT/'output/style-release-20261130/experiment-ledger.sqlite')
    previous,_=ledger(ROOT/'output/style-integration-20261130/experiment-ledger.sqlite')
    def avg(key):return statistics.mean(v['usage'].get(key,0) for v in samples)
    count=len(queue); input_mean=avg('promptTokenCount');output_mean=avg('candidatesTokenCount');thinking=avg('thoughtsTokenCount')
    per=(input_mean*INPUT_PRICE+(output_mean+thinking)*OUTPUT_PRICE)/1e6
    elapsed=[v['elapsed_ms']/1000 for v in samples if 'elapsed_ms' in v]
    limits={'workers':WORKERS,'aggregate_http_rpm':RPM,'input_tpm':TPM,'automatic_generation_retries':0,
            'max_generation_attempts':count,'max_count_token_requests':count,'max_embeddings':0,'max_usd':PROPOSED_CAP}
    now=datetime.now(KST)
    scenarios=[]
    for generations_per_minute in (10,30,50):
        minutes=count/generations_per_minute
        scenarios.append({'generation_per_minute':generations_per_minute,'assumption':'quota and image supply permit this rate, not measured account limit',
            'minimum_minutes':minutes,'finish_kst_if_started_now':(now+timedelta(minutes=minutes)).isoformat()})
    plan={'status':'pending_user_paid_execution_approval','model':'gemini-3.1-flash-lite','standard':True,
        'model_version':read(OUT/'provider-metadata.json')['version'],
        'contract':CONTRACT,'policy_version':policy()['version'],'policy_sha256':digest(policy()),
        'queue_sha256':scope['queue_sha256'],'limits':limits,'max_output_tokens':MAX_OUTPUT,
        'thinking':'MINIMAL; charged as output; no discount assumed','temperature':0,
        'resolution':'one original image at recorded dimensions; no upscale/crop; no explicit mediaResolution override',
        'explicit_context_cache':False,'batch':False,'history':stats,'earlier_separate_experiment':previous,
        'pricing':{'input_usd_per_million':INPUT_PRICE,'output_usd_per_million':OUTPUT_PRICE,'source':PRICE_URL},
        'measurement':{'receipts':len(samples),'input_mean':input_mean,'output_mean':output_mean,
            'thinking_reported_mean':thinking,'missing_thinking_means_not_reported':True,
            'input_min':min(v['usage']['promptTokenCount'] for v in samples),
            'input_max':max(v['usage']['promptTokenCount'] for v in samples),
            'output_max':max(v['usage']['candidatesTokenCount'] for v in samples),
            'generation_seconds_mean':statistics.mean(elapsed),'generation_seconds_max':max(elapsed)},
        'estimate':{'base_usd':count*per,'extra_retry_or_review_usd':0,'proposed_hard_cap_usd':PROPOSED_CAP,
            'hard_cap_not_guaranteed_to_complete':True,'tax_fx_infrastructure_included':False,
            'new_image_or_failed_usage_may_differ':True,
            'past_160_basis':{'old_jobs':9717,'reserved_input_per_job':RESERVED_INPUT,'max_output_per_job':MAX_OUTPUT,
                'reservation_per_job_usd':(RESERVED_INPUT*INPUT_PRICE+MAX_OUTPUT*OUTPUT_PRICE)/1e6,
                'old_sum_usd':9717*(RESERVED_INPUT*INPUT_PRICE+MAX_OUTPUT*OUTPUT_PRICE)/1e6,
                'rounded_cap_usd':160,'extra_retries_included':0},
            'new_worst_static_reservation_usd':count*(RESERVED_INPUT*INPUT_PRICE+MAX_OUTPUT*OUTPUT_PRICE)/1e6,
            'reservation_accounting':'actual receipts + unknown/inflight reservations; unused completed reservation is released, calls never reset'},
        'quota':{'provider_RPM':None,'provider_TPM':None,'provider_RPD_remaining':None,
            'evidence':'model metadata cannot expose project quota; account console not available to this API key',
            'existing_label_cap':30,'existing_label_attempts':stats['attempts'],'existing_remaining':30-stats['attempts'],
            'existing_call_allowance_not_reused_or_extended':True},
        'time':{'at_kst':now.isoformat(),'scenarios':scenarios,'old_5s_delay':'experiment pacing, not provider quota',
            'new_rate':'bounded shared HTTP limiter (count + generate) and bounded workers',
            'today_completion_guaranteed':False,'blockers':['paid execution not approved','provider RPM/TPM/RPD unverified','full image preparation and validity','potential 429/failed observations'],
            'batch':'50% token price but target 24h; not chosen for same-day promise'},
        'approval':{'approved':False,'approval_reference':None,'operating_publication_approved':False}}
    save(OUT/'labeling-plan.json',plan)
    save(OUT/'observation-audit.json',{'source_material':source_material,'existing_observations':observations})
    print({'counts':delta['counts'],'additional':len(addition),'operating_removed':live_delta,
        'labeling_new':count,'expected_usd':round(count*per,4),'published':len(labels['items']),'held':len(labels['held'])})


if __name__=='__main__':main()
