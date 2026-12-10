"""Freeze a supplemental observation proposal; this module makes no API calls."""
from collections import Counter, defaultdict, deque
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import math
import statistics
import pyarrow.parquet as pq
from common.style_artifact import digest
from tools.catalog_final.common import ai_gateway as provider
from . import observation_contract as contract
from .audit import ROOT, OUT, read, save, sha

DEST = OUT/'reobservation-proposal'
MAX_USD = 6
WORKERS = 4
HTTP_RPM = 120
INPUT_TPM = 400000
PILOT_SIZE = 50
PROMPT_TOKEN_ESTIMATE = 800  # Allowance, not a provider token measurement.
IDENTITY_READY = {'4251981', '5795949', '7032840', '7044340', '7288549', '7338530'}
VISIBILITY_DEFER = {'1804765', '2374021', '2377238', '2551389', '4278912'}
QUESTIONS = {
    'sweat_pants_feature_scope_unresolved': '하의 자체에서 보이는 특징만 기록. 상의용 sweat_structure를 판매명에서 추정하지 않음.',
    'pants_concealed_closure_requires_specific_visual_evidence': '일반 바지 플라이와 실제 가려진 여밈 근거를 구분. 양성 응답이면 기존 r4 보류 유지.',
    'collared_tshirt_feature_scope_unresolved': '대상 하나의 칼라·앞 여밈 구조를 관찰하고 셔츠/티셔츠 중복을 추정으로 채우지 않음.',
    'duplicate_pocket_evidence': '같은 포켓을 두 특징으로 중복 관찰했는지 확인.',
    'contradiction:knit_structure:sweat_structure': '실제로 보이는 편직 고리와 소매/몸판 구조를 구분. 상품명은 관찰 근거가 아님.',
    'contradiction:plain_surface:large_graphic': '작은 로고와 넓은 그래픽을 구분. 동시에 모순되는 특징을 붙이지 않음.',
    'catalog_target_mismatch': '등록 상의/아우터를 먼저 식별하고 함께 입은 하의 특징을 가져오지 않음.',
    'target_feature_contamination:shirt_and_inner': '판매 대상 상의와 함께 입은 흰 이너를 분리.',
}


def selection(item):
    key, group = item['item_id'], item['work_group']
    if not item['exact_registered_original']:
        return False, '등록 원본과 일치하는 입력 이미지가 없음'
    if key in VISIBILITY_DEFER:
        return False, '대표 시각 대조에서 허리·주요 윤곽 가림 확인: 전체 상품 사진 필요'
    if group == 'feature_definition_boundary_keep_held' and item['old_target'].get('view') == 'whole':
        return True, QUESTIONS.get(item['reasons'][0], '기존 특징 정의의 경계 재관찰')
    if group == 'observation_conflict_keep_held' and item['old_target'].get('view') == 'whole':
        return True, QUESTIONS[item['reasons'][0]]
    if key in IDENTITY_READY:
        return True, QUESTIONS['catalog_target_mismatch']
    if key == '7373242':
        return True, QUESTIONS['target_feature_contamination:shirt_and_inner']
    if group == 'provider_or_response_failure_requires_separate_retry_approval':
        return False, '실제 원본이 접사/가림: API 실패만 재호출해도 충분한 전체 입력이 되지 않음'
    if group == 'identity_or_catalog_conflict_needs_source_review':
        return False, '판매 대상이 가려지거나 잘려 있거나 단품 정체성이 모호함: 다른 원본/판매 구성 근거 필요'
    return False, '새 전체 사진 또는 구체적인 원근거 보완 필요. 같은 불완전 입력 재호출 보류'


def interleave(jobs):
    groups = defaultdict(deque)
    for job in sorted(jobs, key=lambda x:x['item_id']):
        groups[job['prior_reasons'][0]].append(job)
    result = []
    while any(groups.values()):
        for key in sorted(groups):
            if groups[key]: result.append(groups[key].popleft())
    return result


def main():
    if DEST.exists(): raise ValueError('existing_proposal_preserved')
    inventory = read(OUT/'reobservation-image-inventory.json')
    rows = {r['item_id']:r for r in pq.read_table(
        OUT/'candidate-data/index/v20261208-2300/items.parquet').to_pylist()}
    jobs, deferred = [], []
    for item in inventory:
        selected, reason = selection(item)
        if not selected:
            deferred.append({'item_id':item['item_id'], 'group':item['work_group'],
                'reason':reason, 'prior_reasons':item['reasons'], 'prior_receipt_sha256':item.get('receipt_sha256'),
                'old_result_modified':False, 'human_reviewed':False})
            continue
        image = item['exact_registered_original'][0]
        if sha(ROOT/image['path']) != image['sha256']: raise ValueError('input_changed')
        hint = contract.target_hint(rows[item['item_id']])
        text = contract.prompt(hint)
        binding = {'item_id':item['item_id'], 'catalog_version':'v20261208-2300',
            'source_image_sha256':image['sha256'], 'prior_receipt_sha256':item.get('receipt_sha256'),
            'model':provider.MODEL, 'prompt_version':contract.VERSION,
            'prompt_sha256':hashlib.sha256(text.encode()).hexdigest(),
            'validation_version':contract.VALIDATION_VERSION,
            'style_policy_version':'style-v2-20261130-r2'}
        jobs.append({'item_id':item['item_id'], 'job_sha256':digest(binding), 'binding':binding,
            'image':image, 'target_hint':hint, 'category_l1':hint['category_l1'],
            'request_prompt':text, 'question':reason, 'work_group':item['work_group'],
            'prior_reasons':item['reasons'], 'human_reviewed':False,
            'input_gate':'exact registered image + prior whole-target record; representative visual audit only'})
    jobs = interleave(jobs)
    DEST.mkdir()
    with (DEST/'queue.jsonl').open('x',encoding='utf8') as f:
        for job in jobs: f.write(json.dumps(job,ensure_ascii=False)+'\n')
    (DEST/'item-ids.txt').write_text('\n'.join(j['item_id'] for j in jobs)+'\n')
    save(DEST/'deferred.json',deferred)
    selected = {j['item_id'] for j in jobs}
    receipts = [r for r in inventory if r['item_id'] in selected]
    values = [r['old_actual_usd'] for r in receipts if r.get('old_actual_usd') is not None]
    elapsed = [r['old_elapsed_ms'] for r in receipts if r.get('old_elapsed_ms')]
    max_unit = ((provider.MAX_COUNTED_INPUT + len(json.dumps(contract.schema(),ensure_ascii=False))
        + provider.SCHEMA_MARGIN)*provider.INPUT_PRICE + provider.MAX_OUTPUT*provider.OUTPUT_PRICE)/1e6
    estimated = sum(values) + len(jobs)*PROMPT_TOKEN_ESTIMATE*provider.INPUT_PRICE/1e6
    plan = {'batch_id':'supplemental-observation-20261208-r1', 'approved':False,
        'prepared_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        'queue_sha256':sha(DEST/'queue.jsonl'), 'item_ids_sha256':sha(DEST/'item-ids.txt'),
        'count':len(jobs), 'deferred':len(deferred),
        'groups':dict(Counter(j['work_group'] for j in jobs)),
        'model':provider.MODEL, 'observation_contract':contract.VERSION,
        'validation_version':contract.VALIDATION_VERSION,
        'style_policy_version':'style-v2-20261130-r2', 'schema_sha256':digest(contract.schema()),
        'limits':{'max_generation_attempts':len(jobs), 'max_count_token_requests':len(jobs),
            'max_embeddings':0,'automatic_generation_retries':0,'workers':WORKERS,
            'max_usd':MAX_USD,'http_requests_per_minute':HTTP_RPM,'input_tokens_per_minute':INPUT_TPM,
            'pilot_included':PILOT_SIZE, 'timeout_seconds':provider.TIMEOUT},
        'history':{'previous_batch_generation_attempts':9646, 'previous_budget_reused':False,
            'previous_known_actual_usd':12.897552,'previous_unknown_reserved_usd':0.016043,
            'operating_search_budget_reserved_for_demo':{'embedding_remaining':77,'generation_remaining':6}},
        'cost':{'currency':'USD','tax_included':False,'input_per_million':provider.INPUT_PRICE,
            'output_including_thoughts_per_million':provider.OUTPUT_PRICE,
            'price_source':'https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite',
            'old_same_ids_known_actual_usd':sum(values),'old_same_ids_receipt_count':len(values),
            'estimated_new_total_usd':estimated,'estimated_prompt_extra_tokens_per_request':PROMPT_TOKEN_ESTIMATE,
            'maximum_reserved_per_request_usd':max_unit,'maximum_all_requests_reserved_usd':max_unit*len(jobs),
            'count_tokens_before_each_generation':True,'unknown_usage_is_not_zero':True},
        'throughput':{'old_same_ids_mean_ms':statistics.mean(elapsed),
            'old_same_ids_p95_ms':sorted(elapsed)[math.ceil(len(elapsed)*.95)-1],
            'http_two_requests_per_item_floor_minutes':len(jobs)*2/HTTP_RPM,
            'estimated_execution_minutes':[15,30], 'estimate_not_measurement':True,
            'update_from_first_50':True, 'quota_evidence_sha256':sha(OUT/'provider-quota-ui.json')},
        'preflight':['verify existing API key belongs to the observed project without displaying key',
            'fresh model metadata; no model switch', 'queue/source/image hashes and approval match',
            'exclusive process lock and durable new ledger; preserve old ledger',
            'first 50 included in total; representative/edge visual readback before automatic continuation'],
        'stop':['two common contract/target/visibility errors in rolling 50',
            '401/403, exhausted daily quota, repeated 429',
            'known cost + in-flight/unknown reservations would exceed cap',
            'input/source/policy mismatch or missing approval'],
        'scope':['new observations are candidates, not publication',
            'partial/detail/ambiguous/contradictory outputs remain held',
            'all previous closure quarantine and human decisions preserved',
            'no operating search calls, no embeddings, no deployment'],
        'source_sha256':{p:sha(ROOT/p) for p in (
            'tools/catalog_followup/observation_contract.py','tools/catalog_final/resume_contract.py',
            'tools/style_integration/observation.py','tools/catalog_final/common/ai_gateway.py',
            'tools/catalog_final/checkpoint.py','tools/catalog_final/resume_control.py')},
        'new_generation_calls':0, 'new_embeddings':0, 'human_review_count':0}
    assert len(jobs)+len(deferred)==1373
    assert max_unit*len(jobs) < MAX_USD
    save(DEST/'plan.json',plan)
    print(json.dumps({k:plan[k] for k in ('count','deferred','groups','queue_sha256','item_ids_sha256','cost','throughput')},ensure_ascii=False))


if __name__ == '__main__': main()
