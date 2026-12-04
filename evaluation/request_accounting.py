"""Pure accounting: attempts are not equivalent to successful HTTP samples."""
def fallback_flags(body):
    trace=(body.get('trace') or []) if isinstance(body,dict) else []
    fallback=any(t.get('status')=='fallback' or t.get('source')=='fallback' for t in trace)
    dependency=any(t.get('stage')=='fallback' or
        (t.get('stage') in ('rec','search','O1') and t.get('status') in ('failed','fallback')) for t in trace)
    timeout=any('timeout' in str(t).casefold() or 'timed out' in str(t).casefold() for t in trace)
    retries=sum(sum(r.get('status')=='failed' for r in (t.get('retry_history') or [])) for t in trace)
    # Old traces discard the exception subtype. A 2s dependency failure is not
    # sufficient evidence to classify it as a confirmed timeout.
    return {'fallback':fallback,'dependency_fallback':dependency,'explicit_timeout':timeout,'failed_internal_attempts_in_trace':retries}


def request_counts(records,attempts=None):
    finished=list(records)
    starts=list(attempts) if attempts is not None else finished
    completed_ids={r.get('request_id') for r in finished}
    incomplete=sum(r.get('request_id') not in completed_ids for r in starts) if attempts is not None else None
    code=lambda r:r.get('status_code',r.get('status'))
    error=lambda r:r.get('error_kind')
    ok=lambda r:code(r) is not None and 200<=code(r)<300 and not error(r)
    flags=[fallback_flags(r.get('body') or {}) for r in finished if ok(r)]
    return {'attempts':len(starts),'responses_received':sum(code(r) is not None for r in finished),
        'completed_requests':len(finished),'failed_completed_requests':sum(not ok(r) for r in finished),
        'successful_response_samples':sum(ok(r) for r in finished),
        'http_errors':sum(code(r) is not None and code(r)>=400 for r in finished),
        'transport_exceptions':sum(error(r) in ('timeout','transport') for r in finished),
        'timeouts':sum(error(r)=='timeout' for r in finished),
        'response_parse_errors':sum(error(r)=='response_parse' for r in finished),
        'contract_errors':sum(error(r)=='catalog_version' for r in finished),
        'incomplete_requests':incomplete,
        'successful_http_with_fallback':sum(f['fallback'] for f in flags),
        'successful_http_with_dependency_fallback':sum(f['dependency_fallback'] for f in flags),
        'successful_http_with_explicit_timeout':sum(f['explicit_timeout'] for f in flags),
        'successful_http_with_failed_internal_attempts':sum(f['failed_internal_attempts_in_trace']>0 for f in flags),
        'timeout_subtype_unknown_for_legacy_dependency_failures':sum(f['dependency_fallback'] and not f['explicit_timeout'] for f in flags)}
