"""HTTP timings through full response-body receipt; retain slow and failed calls."""
from evaluation.metrics import latency
from evaluation.collector import write_json
from evaluation.request_accounting import request_counts,fallback_flags

SAMPLES = 100
WARMUP = 5
TARGETS = {'recommend':200, 'search':200, 'personalized_search':200, 'outfit':500, 'swap':100}


def measure(c, swap_payload, samples=SAMPLES, conditions=None):
    result = dict(ai_disabled=True, concurrency=1, transport='isolated evaluator container to Docker service', warmup=WARMUP,
                  conditions={}, host_load='not continuously sampled; Docker snapshots in environment evidence')
    for condition, target in TARGETS.items():
        if conditions is not None and condition not in conditions:continue
        rows = []; warmup = []
        for i in range(WARMUP+samples):
            user = f'm6-latency-{condition}-{i}'
            if condition == 'recommend':
                path, method, payload = '/api/recommend', 'GET', dict(user_id=user, top_n=50)
            elif condition in ('search', 'personalized_search'):
                path = '/api/search' if condition == 'search' else '/api/personalized-search'
                method, payload = 'POST', dict(query='검정 와이드 슬랙스', top_k=50)
                if condition == 'personalized_search': payload['user_id'] = user
            elif condition == 'outfit':
                path, method, payload = '/api/budget-set', 'POST', dict(user_id=user, budget=200000)
            else:
                path, method, payload = '/api/outfit/swap', 'POST', swap_payload
            record = c.call('gateway', path, payload, method, phase='warmup' if i<WARMUP else 'latency',allow_failure=True)
            sample = dict(ms=record['ms'], status=record['status'], request_id=record['request_id'],
                          response_request_id=record['response_request_id'],status_code=record['status_code'],
                          started_at=record['started_at'],ended_at=record['ended_at'],error_kind=record['error_kind'],error_type=record['error_type'],
                          server_timing=record.get('server_timing'),
                          trace=record['body'].get('trace'), cache_hit=record['body'].get('cache_hit'),
                          result_count=len(record['body'].get('recommendations', record['body'].get('results',
                                           record['body'].get('sets',record['body'].get('alternatives', []))))))
            sample['fallback_flags']=fallback_flags(record['body'])
            (warmup if i<WARMUP else rows).append(sample)
        value = latency(rows, target)
        value.update(warmup_samples=warmup, successful_responses=sum(r['status']==200 and not r['error_kind'] for r in rows),
                     planned_requests=samples,measurement_complete=len(rows)==samples,
                     accounting=request_counts([{**r,'body':{'trace':r.get('trace') or []}} for r in rows],rows),
                     cache='unique user => recommendation response cache miss; no search/outfit result cache; '
                           'rule intent and persona-fit intermediary caches warm; swap pool cache warm',
                     response_cache_hits=sum(r['cache_hit'] is True for r in rows))
        if any(r['status']!=200 or r['error_kind'] for r in rows) or condition=='recommend' and value['response_cache_hits']:
            value['status']='fail'; value['reason']='http_failure_or_response_cache_hit'
        result['conditions'][condition] = value
        print(condition, round(value['p95_ms'],2), 'ms p95', flush=True)
    result['historical_m5'] = dict(max_ms=1717.45, r2_ms=1644.71, provider_calls=0,
                                 reason='slow R2 observed; not evidence of AI generation delay')
    slow = []
    for key, value in result['conditions'].items():
        for row in value['samples']:
            if row['ms'] > TARGETS[key]: slow.append({'condition':key, **row})
    result['over_target_requests'] = slow
    result['p95_is_not_maximum_guarantee'] = True
    write_json(c.folder/'latency.json', result)
    return result
