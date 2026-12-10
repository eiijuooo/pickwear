"""Admission of unchanged garment-scope observations, with linked prior attempts."""
import hashlib
import json
from common.style_artifact import digest
from common.style_reobservation_source import canonical_binding
from common import style_target_observation as contract
from common import style_garment_contract as grouped
from common import style_evidence_contract as evidence
from common import style_feature_notes as linked

ENVELOPE='garment-recovery-source-envelope-v1'
PROJECTION='v12-unchanged-garment-target-features'
HINT_FIELDS=('category_l1','category_l2','sub_category_raw','color')
MAX_ADDITIONAL=961
MAX_TOTAL=2210
MAX_COST=6
CONTRACTS={m.VERSION:m for m in (contract,grouped,evidence,linked)}


def verify(record,expected_policy_sha):
    proof=record.get('provenance',{});text=proof.get('original_receipt_text')
    if (proof.get('type')!=ENVELOPE or not isinstance(text,str)
        or hashlib.sha256(text.encode()).hexdigest()!=proof.get('original_receipt_sha256')):
        raise ValueError('recovery_original_receipt_missing_or_changed')
    raw=json.loads(text);job=proof.get('queue_record',{});approval=proof.get('scope_amendment',{})
    if digest(job)!=proof.get('queue_record_sha256') or digest(approval)!=proof.get('scope_amendment_sha256'):
        raise ValueError('recovery_provenance_hash_mismatch')
    prior=job.get('previous_request',{});old=prior.get('binding',{});new=job.get('binding',{})
    definition=CONTRACTS.get(new.get('prompt_version'))
    if definition is None:raise ValueError('recovery_unknown_contract')
    if definition is not contract:
        previous=job.get('original_recovery_request',{});pb=previous.get('binding',{})
        changed={'prompt_version','validation_version','prompt_sha256','schema_sha256','original_recovery_key'}
        if (digest(previous)!=job.get('original_queue_record_sha256') or digest(pb)!=previous.get('job_sha256')
            or new.get('original_recovery_key')!=previous.get('job_sha256')
            or pb.get('prompt_version')!=contract.VERSION
            or any(job.get(k)!=previous.get(k) for k in ('item_id','image','target_hint','previous_request'))
            or {k:v for k,v in new.items() if k not in changed}!={k:v for k,v in pb.items() if k not in changed}):
            raise ValueError('recovery_grouped_revision_changed')
    limits=approval.get('limits',{})
    if (not approval.get('approved') or approval.get('policy_sha256')!=expected_policy_sha
        or approval.get('model')!='gemini-3.1-flash-lite'
        or limits.get('max_additional_generation_attempts')!=MAX_ADDITIONAL
        or limits.get('max_generation_attempts')!=MAX_TOTAL or limits.get('max_usd')!=MAX_COST
        or limits.get('max_embeddings')!=0 or limits.get('automatic_generation_retries')!=0
        or new.get('target_list_sha256')!=approval.get('target_list_sha256')
        or new.get('recovery_version')!=approval.get('version')
        or new.get('model')!=approval.get('model') or new.get('style_policy_version')!=old.get('style_policy_version')
        or digest(prior)!=job.get('previous_request_sha256') or digest(old)!=prior.get('job_sha256')
        or new.get('previous_job_sha256')!=prior.get('job_sha256')
        or new.get('catalog_version')!=old.get('catalog_version')
        or any(job.get(k)!=prior.get(k) for k in ('item_id','image','target_hint'))
        or new.get('validation_version')!=definition.VALIDATION_VERSION
        or new.get('schema_sha256')!=digest(definition.schema())
        or new.get('request_kind')!=job.get('request_kind')
        or job.get('request_kind') not in ('renewed_observation','first_generated_observation')):
        raise ValueError('recovery_scope_or_input_changed')
    if (raw.get('binding')!=new or digest(new)!=job.get('job_sha256')
        or raw.get('job_sha256')!=job['job_sha256'] or raw.get('item_id')!=job['item_id']
        or new.get('item_id')!=job['item_id'] or new.get('source_image_sha256')!=job.get('image',{}).get('sha256')
        or set(job.get('target_hint',{}))!=set(HINT_FIELDS)
        or job.get('request_prompt')!=definition.prompt({k:job['target_hint'][k] for k in HINT_FIELDS})
        or hashlib.sha256(job['request_prompt'].encode()).hexdigest()!=new.get('prompt_sha256')
        or raw.get('status')!='ok' or record.get('status')!=raw['status']
        or record.get('value')!=raw.get('value')
        or record.get('binding')!=canonical_binding(raw,job,expected_policy_sha)):
        raise ValueError('recovery_response_or_binding_changed')


def feature_source(record,label,item):
    binding=record.get('binding',{});hint={k:item.get(k) for k in HINT_FIELDS}
    definition=CONTRACTS.get(binding.get('contract_version'))
    if (definition is None or label.get('projection')!=PROJECTION
        or label.get('validation_version')!=definition.VALIDATION_VERSION
        or label.get('admission_version')!=definition.VALIDATION_VERSION
        or digest(hint)!=binding.get('target_hint_sha256')):
        raise ValueError('recovery_validation_or_target_changed')
    job=record.get('provenance',{}).get('queue_record',{})
    result=definition.validate(record.get('value'),job.get('binding'),job.get('binding'),hint)
    if result.get('publication')!='auto_candidate_pending_policy':raise ValueError('recovery_observation_held')
    projected=definition.projection(record['value']) if hasattr(definition,'projection') else record['value']
    if label.get('target_observation')!=projected['target']:raise ValueError('recovery_target_changed')
    target=projected['target']
    if hint.get('category_l1')=='pants' and target['view']=='whole' and grouped.WAIST_HIDDEN.search(target['description']):
        raise ValueError('recovery_occluded_waist_cannot_publish_whole')
    if definition is grouped and target['view']!='whole' and 'absent' in record['value']['local_features'].values():
        raise ValueError('recovery_local_absence_scope_unverified')
    return projected['features']
