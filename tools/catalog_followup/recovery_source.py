"""Envelope original observation receipts without modifying their content."""
import json
import hashlib
from common.style_artifact import digest
from common.style_policy import policy
from common.style_reobservation_source import canonical_binding
from common.style_recovery_source import ENVELOPE,PROJECTION,CONTRACTS,verify
from common import style_garment_contract as grouped
from .audit import read,sha


def wrap(path,validation_path,job,amendment):
    raw,result=read(path),read(validation_path)
    if result.get('publication')!='auto_candidate_pending_policy':raise ValueError('not_a_valid_candidate')
    envelope={'status':raw['status'],'value':raw['value'],
        'binding':canonical_binding(raw,job,digest(policy())),
        'provenance':{'type':ENVELOPE,'original_receipt_text':path.read_text(),
            'original_receipt_sha256':sha(path),'queue_record':job,'queue_record_sha256':digest(job),
            'scope_amendment':amendment,'scope_amendment_sha256':digest(amendment)}}
    verify(envelope,digest(policy()))
    text=json.dumps(envelope,ensure_ascii=False,sort_keys=True)
    definition=CONTRACTS[job['binding']['prompt_version']]
    obs=definition.projection(raw['value']) if hasattr(definition,'projection') else raw['value']
    label={'item_id':job['item_id'],**result['classification'],'observations':obs['features'],
        'target_observation':obs['target'],'binding':envelope['binding'],
        'raw_sha256':hashlib.sha256(text.encode()).hexdigest(),'original_receipt_sha256':sha(path),
        'validation_sha256':sha(validation_path),'projection':PROJECTION,
        'validation_version':definition.VALIDATION_VERSION,'admission_version':definition.VALIDATION_VERSION,
        'human_status':'unreviewed','publication':'review_candidate','automatic_validation':'passed','hold_reasons':[]}
    return label,text
