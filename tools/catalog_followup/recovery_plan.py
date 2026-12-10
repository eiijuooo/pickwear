"""Audit-first reobservation approval; no provider call and no operating writes."""
import copy
from datetime import datetime
import hashlib
import json
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from common.style_policy import policy
from common import style_target_observation as contract
from .audit import ROOT,OUT,read,save,sha
from .expanded_audit import DEST as PRIOR,LEDGER

DEST=ROOT/'output/catalog-maintenance-20261209-r5'
REQUEST=__import__('pathlib').Path('/Users/ga-eun/.codex/attachments/9c73cf63-b29d-4f83-9378-3675f8e23dee/붙여넣은 텍스트.txt')
LIMITS={'max_additional_generation_attempts':961,'max_generation_attempts':2210,
    'max_count_token_requests':2213,'max_usd':6,'max_embeddings':0,'automatic_generation_retries':0,
    'workers_initial':4,'workers_max':8,'http_requests_per_minute':120,'input_tokens_per_minute':400000}


def main():
    remaining=read(PRIOR/'remaining-reasons.json')['rows']
    # Whole/neutral/outside require renewed view verification after sampled occlusion errors.
    free=[r for r in read(DEST/'free-revalidation-candidates.json') if r['validation']['classification']['state']=='style_evidence']
    free_ids={r['item_id'] for r in free};assert len(free_ids)==61
    save(DEST/'free-revalidation-admitted.json',{'rows':free,'count':len(free),'human_reviewed':0,
        'basis':'individual raw proof passes unchanged r2 guards; unrelated cohort error no longer overrides independent evidence',
        'neutral_outside_not_freely_promoted':45})
    original={r['item_id']:r for r in map(json.loads,(PRIOR/'expansion-queue.jsonl').read_text().splitlines())}
    target=[{'item_id':r['item_id'],'previous_state':r['state'],'previous_generation_attempts':r['generation_attempts'],
        'previous_receipt_sha256':r['raw_sha256'],'previous_reasons':r['specific_reasons']} for r in remaining]
    save(DEST/'approved-targets.json',target);target_sha=sha(DEST/'approved-targets.json')
    jobs=[];deferred=[]
    for row in remaining:
        key=row['item_id']
        if key in free_ids:continue
        if key not in original:deferred.append({'item_id':key,'reason':'no_exact_registered_original_image'});continue
        old=original[key];job=copy.deepcopy(old);request=contract.prompt(old['target_hint'])
        job.update(previous_request=old,previous_request_sha256=digest(old),
            request_kind='renewed_observation' if row['generation_attempts'] else 'first_generated_observation',
            prior_issues=row['specific_reasons'],request_prompt=request)
        job['binding']={'item_id':key,'catalog_version':old['binding']['catalog_version'],
            'source_image_sha256':old['image']['sha256'],'model':'gemini-3.1-flash-lite',
            'prompt_version':contract.VERSION,'prompt_sha256':hashlib.sha256(request.encode()).hexdigest(),
            'validation_version':contract.VALIDATION_VERSION,'schema_sha256':digest(contract.schema()),
            'style_policy_version':policy()['version'],'target_list_sha256':target_sha,
            'recovery_version':'remaining-961-20261209-r1','request_kind':job['request_kind'],
            'previous_job_sha256':old['job_sha256'],'previous_receipt_sha256':row['raw_sha256']}
        job['job_sha256']=digest(job['binding']);assert sha(ROOT/job['image']['path'])==job['image']['sha256']
        jobs.append(job)
    priority=['2751758','2154603','3323598','2503077','2709031','1930156','2426054','2926503','3035463','3154969']
    jobs.sort(key=lambda j:(priority.index(j['item_id']) if j['item_id'] in priority else 20 if 'provider_http_400' in j['prior_issues'] else 30 if j['request_kind']=='first_generated_observation' else 40,j['item_id']))
    with (DEST/'recovery-queue.jsonl').open('x') as f:
        for j in jobs:f.write(json.dumps(j,ensure_ascii=False)+'\n')
    save(DEST/'input-deferred.json',deferred)
    before=read(DEST/'start.json')['ledger']
    sources=('common/style_target_observation.py','common/style_visible_scope.py','common/style_visible_admission.py',
             'tools/catalog_final/common/ai_gateway.py','tools/catalog_final/checkpoint.py')
    approval={'version':'remaining-961-20261209-r1','approved':True,'approval_source_sha256':sha(REQUEST),
        'parent_amendment_sha256':sha(PRIOR/'scope-amendment.json'),'original_plan_sha256':sha(OUT/'reobservation-proposal/plan.json'),
        'before_rows_sha256':sha(DEST/'start-ledger-rows.json'),'prior_generation_attempts':before['attempts'],
        'prior_known_usd':before['known'],'prior_unknown_reserved_usd':before['unknown'],
        'target_list_sha256':target_sha,'queue_sha256':sha(DEST/'recovery-queue.jsonl'),'count':len(jobs),
        'model':'gemini-3.1-flash-lite','policy_sha256':digest(policy()),'limits':LIMITS,
        'source_sha256':{p:sha(ROOT/p) for p in sources},'image_bytes_changed':False,
        'price_completion_required_for_label_deploy':False,'operating_prices_inherited':True,'frontend_deploy':False}
    save(DEST/'scope-amendment.json',approval)
    preflight=read(PRIOR/'provider-preflight.json');preflight.update(observed_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        observed_usage={'RPM':63,'TPM':168110,'RPD':1260},actual_new_generation_calls=0)
    save(DEST/'provider-preflight.json',preflight)
    print(json.dumps({'free_revalidation':len(free),'queue':len(jobs),'missing_image':len(deferred),'call_cap':2210,'cost_cap_total':6}))


if __name__=='__main__':main()
