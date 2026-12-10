"""AI attempt journal with redacted failure diagnostics, never request content."""
import json
import logging
from datetime import datetime,timezone

FIELDS=('point','kind','status','provider_calls','requested_model','response_model',
        'started_at','finished_at',
        'reason','failure_category','timeout_seconds','remaining_before_provider_seconds',
        'wait_ms','provider_ms','provider_timing','validation_ms','usage','elapsed_ms',
        'limit_scope','limit_blockers','reset_at','daily_basis','error_phase','provider_error','remaining_at_start_seconds','cache_lookup_ms','provider_response_received')

def emit(policy,config,record,event='completed'):
    row={k:record[k] for k in FIELDS if k in record}
    row.update(event=event,at=datetime.now(timezone.utc).isoformat(),request_id=policy.request_id,
               run_id=config.get('AI_RUN_ID'),ledger='ai:run:'+str(config.get('AI_RUN_ID')),
               daily_basis='UTC')
    logging.getLogger('uvicorn.error').info('AI_AUDIT %s',json.dumps(row,ensure_ascii=False))
