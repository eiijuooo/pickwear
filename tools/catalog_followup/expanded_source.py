"""Wrap the original provider bytes; publication never repairs an observation."""
import json
from common.style_artifact import digest
from common.style_policy import policy
from common.style_reobservation_source import canonical_binding
from common.style_expanded_source import ENVELOPE, verify
from common.style_visible_scope import PROJECTION
from common.style_visible_admission import VERSION as ADMISSION
from .audit import read, sha


def wrap(path, validation_path, job, original, amendment):
    raw, result = read(path), read(validation_path)
    envelope = {'status':raw['status'], 'value':raw['value'],
        'binding':canonical_binding(raw, job, digest(policy())),
        'provenance':{'type':ENVELOPE, 'original_receipt_text':path.read_text(),
            'original_receipt_sha256':sha(path), 'queue_record':job, 'queue_record_sha256':digest(job),
            'original_queue_record':original, 'original_queue_record_sha256':digest(original),
            'scope_amendment':amendment, 'scope_amendment_sha256':digest(amendment)}}
    verify(envelope, digest(policy()))
    text = json.dumps(envelope, ensure_ascii=False, sort_keys=True)
    raw_sha = __import__('hashlib').sha256(text.encode()).hexdigest()
    label = {'item_id':job['item_id'], **result['classification'], 'observations':raw['value']['features'],
        'target_observation':raw['value']['target'], 'binding':envelope['binding'], 'raw_sha256':raw_sha,
        'original_receipt_sha256':sha(path), 'validation_sha256':sha(validation_path),
        'projection':PROJECTION, 'validation_version':result['validation_version'],
        'admission_version':ADMISSION,
        'human_status':'unreviewed', 'publication':'review_candidate', 'automatic_validation':'passed',
        'hold_reasons':[]}
    return label, text
