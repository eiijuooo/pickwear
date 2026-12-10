"""Verify an additive provenance envelope; never repair the provider response."""
import hashlib
import json
from common.style_artifact import digest

ENVELOPE = 'supplemental-observation-source-envelope-v1'
CONTRACT = 'visible-target-features-v7-reobserve-20261208-r1'
REVISION_VALIDATORS = {
    'visible-target-features-v8-scope-20261208-r1': 'target-visibility-guard-v6-r4-scope-r1',
    'visible-target-features-v9-precise-20261209-r1': 'target-visibility-guard-v6-r4-precise-r1',
}
CONTRACTS = {CONTRACT, *REVISION_VALIDATORS}
REVISION_BINDING_FIELDS = {'prompt_version', 'prompt_sha256', 'validation_version', 'original_job_sha256'}


def verify_revision(job, proof):
    """A refined prompt cannot acquire a new product/image or replace a response."""
    original = proof.get('original_queue_record', {})
    original_sha = digest(original)
    if (original_sha != proof.get('original_queue_record_sha256')
            or original_sha != job.get('original_queue_record_sha256')):
        raise ValueError('reobservation_original_queue_changed')
    old, new = original.get('binding', {}), job.get('binding', {})
    if (old.get('prompt_version') != CONTRACT or digest(old) != original.get('job_sha256')
            or original.get('job_sha256') != job.get('original_job_sha256')
            or new.get('original_job_sha256') != original.get('job_sha256')
            or new.get('validation_version') != REVISION_VALIDATORS.get(new.get('prompt_version'))
            or any(job.get(k) != original.get(k) for k in ('item_id','image','target_hint'))
            or {k:v for k,v in new.items() if k not in REVISION_BINDING_FIELDS}
                != {k:v for k,v in old.items() if k not in REVISION_BINDING_FIELDS}
            or hashlib.sha256(original.get('request_prompt','').encode()).hexdigest() != old.get('prompt_sha256')):
        raise ValueError('reobservation_revision_scope_changed')


def canonical_binding(raw, job, policy_sha):
    binding=job['binding']
    return {'item_id':job['item_id'],'catalog_version':binding['catalog_version'],
        'contract_version':binding['prompt_version'],'prompt_sha256':binding['prompt_sha256'],
        'policy_sha256':policy_sha,'target_hint_sha256':digest(job['target_hint']),
        'image_sha256':job['image']['sha256'],'original_image_sha256':job['image']['sha256'],
        'input_transform':'unchanged_selected_source_file',
        'source_receipt_binding_sha256':digest(raw['binding'])}


def verify(record, expected_policy_sha):
    proof=record.get('provenance',{})
    if proof.get('type')!=ENVELOPE:raise ValueError('reobservation_provenance_missing')
    text=proof.get('original_receipt_text')
    if not isinstance(text,str) or hashlib.sha256(text.encode()).hexdigest()!=proof.get('original_receipt_sha256'):
        raise ValueError('reobservation_original_receipt_hash_mismatch')
    raw=json.loads(text);job=proof.get('queue_record',{})
    if digest(job)!=proof.get('queue_record_sha256'):
        raise ValueError('reobservation_queue_record_changed')
    binding=job.get('binding',{})
    if (raw.get('binding')!=binding or digest(binding)!=job.get('job_sha256')
            or raw.get('job_sha256')!=job.get('job_sha256') or raw.get('item_id')!=job.get('item_id')
            or binding.get('item_id')!=job.get('item_id') or binding.get('prompt_version') not in CONTRACTS
            or binding.get('source_image_sha256')!=job.get('image',{}).get('sha256')
            or hashlib.sha256(job.get('request_prompt','').encode()).hexdigest()!=binding.get('prompt_sha256')
            or proof.get('execution_policy_sha256')!=expected_policy_sha):
        raise ValueError('reobservation_input_or_policy_binding_mismatch')
    if binding.get('prompt_version') in REVISION_VALIDATORS:
        verify_revision(job, proof)
    if (raw.get('status')!='ok' or raw.get('value')!=record.get('value')
            or record.get('status')!=raw['status']
            or record.get('binding')!=canonical_binding(raw,job,expected_policy_sha)):
        raise ValueError('reobservation_response_or_metadata_changed')
