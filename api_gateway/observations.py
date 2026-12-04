"""New observation window, without resetting lifetime metrics or AI ledgers."""
from datetime import datetime,timezone
from common.redis_state import StateUnavailable

AI_PATHS={'/api/search','/api/personalized-search','/api/onboarding','/api/explain-results','/api/admin/onboarding-compare'}
OBSERVATION_SCHEMA_VERSION=2
DEPENDENCIES={'redis','rec','search','minio','gateway'}
POLICY_REASONS=('ai_disabled','ai_not_allowed','ai_call_limit','ai_budget_exhausted','no_query','candidate_minmax_only')

def record(state,path,work,ai_count=0):
    now=datetime.now(timezone.utc).isoformat()
    traffic='admin' if path.startswith('/api/admin/') else 'health' if path=='/health' else 'api'
    failures=set()
    for row in work.pipe.trace:
        if row.get('status')!='fallback' and row.get('source')!='fallback':continue
        note=str(row.get('note',''))
        kind=('policy' if any(reason in note for reason in POLICY_REASONS) else
              'dependency' if work.degraded & DEPENDENCIES or 'unavailable' in note or 'timeout' in note else 'unclassified')
        failures.add((kind,str(row.get('stage','unknown'))))
    def build(p):
        p.set(state.key('metrics:observation:v2:start'),now,nx=True)
        p.hincrby(state.key('metrics:observation:v2:counts'),'requests',1)
        p.hincrby(state.key('metrics:observation:v2:counts'),'traffic:'+traffic,1)
        if ai_count is None:p.hincrby(state.key('metrics:observation:v2:counts'),'ai_unknown_responses',1)
        else:p.hincrby(state.key('metrics:observation:v2:counts'),'provider_attempts',int(ai_count))
        for kind,stage in failures:p.hincrby(state.key('metrics:observation:v2:fallback'),kind+':'+stage,1)
    state.run(build)


def read(state):
    start,counts,fallback=state.run(lambda p:(p.get(state.key('metrics:observation:v2:start')),
        p.hgetall(state.key('metrics:observation:v2:counts')),p.hgetall(state.key('metrics:observation:v2:fallback'))))
    counts={k:int(v) for k,v in counts.items()};den=counts.get('requests',0);unknown=counts.get('ai_unknown_responses',0)
    return {'schema_version':OBSERVATION_SCHEMA_VERSION,'started_at':start,'status':'observed' if start else 'unconfirmed','counts':counts,
            'fallback':[{'kind':k.split(':',1)[0],'stage':k.split(':',1)[1],'count':int(v)} for k,v in fallback.items()],
            'ai_calls_per_request':{'value':counts.get('provider_attempts',0)/den if den and not unknown else None,
                 'numerator':counts.get('provider_attempts') if start else None,'denominator':den if start else None,
                 'unknown_responses':unknown},
            'scope':'completed gateway HTTP requests after started_at; admin/health/API included; synthetic users included, isolated namespaces excluded',
            'deduplication':'one count per HTTP request + stage + kind; parent/child stages are not summed as unique incidents'}
