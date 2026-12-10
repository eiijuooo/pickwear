"""Admit unchanged expanded observations with the original input/approval chain."""
import hashlib
import json

from common.style_artifact import digest
from common.style_reobservation_source import canonical_binding
from common.style_visible_scope import validate, PROJECTION

ENVELOPE = 'expanded-observation-source-envelope-v1'
CONTRACTS = {
    'visible-target-features-v10-local-evidence-20261209-r2': 'attribute-visibility-guard-20261209-r1',
    'visible-target-features-v11-scoped-20261209-r1': 'attribute-visibility-guard-20261209-r2',
}
BASE_CONTRACT = 'visible-target-features-v10-local-evidence-20261209-r1'
CHANGED_BINDING = {'prompt_version', 'prompt_sha256', 'validation_version', 'schema_sha256',
                   'original_expansion_key', 'local_only'}
HINT_FIELDS = ('category_l1', 'category_l2', 'sub_category_raw', 'color')
LOCAL_FEATURES = ('regular_outline', 'oversized_outline', 'straight_work_cut', 'plain_surface')
MAX_ADDITIONAL = 1167
MAX_TOTAL = 1449
MAX_COST = 6


def verify(record, expected_policy_sha):
    proof = record.get('provenance', {})
    text = proof.get('original_receipt_text')
    if (proof.get('type') != ENVELOPE or not isinstance(text, str)
            or hashlib.sha256(text.encode()).hexdigest() != proof.get('original_receipt_sha256')):
        raise ValueError('expanded_original_receipt_missing_or_changed')
    raw = json.loads(text)
    job, original, approval = (proof.get(k, {}) for k in
                               ('queue_record', 'original_queue_record', 'scope_amendment'))
    for key, value in (('queue_record', job), ('original_queue_record', original), ('scope_amendment', approval)):
        if digest(value) != proof.get(key + '_sha256'):
            raise ValueError('expanded_provenance_hash_mismatch')
    old, new = original.get('binding', {}), job.get('binding', {})
    limits = approval.get('limits', {})
    if (not approval.get('approved') or approval.get('policy_sha256') != expected_policy_sha
            or approval.get('model') != 'gemini-3.1-flash-lite'
            or limits.get('max_additional_generation_attempts') != MAX_ADDITIONAL
            or limits.get('max_generation_attempts') != MAX_TOTAL or limits.get('max_usd') != MAX_COST
            or limits.get('max_embeddings') != 0 or limits.get('automatic_generation_retries') != 0
            or new.get('target_list_sha256') != approval.get('target_list_sha256')
            or new.get('model') != approval.get('model') or old.get('prompt_version') != BASE_CONTRACT
            or digest(old) != original.get('job_sha256') or digest(new) != job.get('job_sha256')
            or original.get('job_sha256') != job.get('original_expansion_key')
            or original.get('job_sha256') != new.get('original_expansion_key')
            or digest(original) != job.get('original_queue_record_sha256')
            or new.get('validation_version') != CONTRACTS.get(new.get('prompt_version'))
            or {k:v for k,v in old.items() if k not in CHANGED_BINDING}
                != {k:v for k,v in new.items() if k not in CHANGED_BINDING}
            or any(job.get(k) != original.get(k) for k in ('item_id', 'image', 'target_hint', 'request_kind'))):
        raise ValueError('expanded_scope_or_input_changed')
    if (raw.get('binding') != new or raw.get('job_sha256') != job['job_sha256']
            or raw.get('item_id') != job['item_id'] or new.get('item_id') != job['item_id']
            or new.get('source_image_sha256') != job.get('image', {}).get('sha256')
            or hashlib.sha256(job.get('request_prompt', '').encode()).hexdigest() != new.get('prompt_sha256')
            or raw.get('status') != 'ok' or record.get('status') != raw['status']
            or raw.get('value') != record.get('value')
            or record.get('binding') != canonical_binding(raw, job, expected_policy_sha)):
        raise ValueError('expanded_response_or_binding_changed')


def feature_source(record, label, item):
    from common.style_visible_admission import VERSION as ADMISSION, reasons
    binding = record.get('binding', {})
    contract = binding.get('contract_version')
    if (contract not in CONTRACTS or label.get('validation_version') != CONTRACTS[contract]
            or label.get('projection') != PROJECTION or label.get('admission_version') != ADMISSION):
        raise ValueError('expanded_validation_not_pinned')
    hint = {k:item.get(k) for k in HINT_FIELDS}
    if digest(hint) != binding.get('target_hint_sha256'):
        raise ValueError('expanded_catalog_target_changed')
    job = record.get('provenance', {}).get('queue_record', {})
    input_binding = job.get('binding', {})
    value = record.get('value')
    result = validate(value, input_binding, input_binding, hint)
    if result.get('publication') != 'auto_candidate_pending_policy':
        raise ValueError('expanded_observation_held')
    if reasons(value):
        raise ValueError('expanded_observation_semantic_hold')
    if input_binding.get('local_only'):
        if (value['target']['view'] not in ('partial', 'detail') or value['target']['outline_visible']
                or any(value['features'][k] != 'unobservable' for k in LOCAL_FEATURES)):
            raise ValueError('expanded_local_scope_overclaim')
    if label.get('target_observation') != value['target']:
        raise ValueError('expanded_target_observation_changed')
    return value['features']
