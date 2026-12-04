"""Read-only Redis observations; missing denominators remain unknown."""
from datetime import datetime, timezone
import json
import numpy as np
from api_gateway.observations import read as observations
from common.ai_gateway import configuration
from rec_models.bandit_store import Snapshot, ucb_values

EVENT_TYPES=('view','click','cart','purchase','search','image_error','outfit_pick')
POINTS=('A3','A4','A5')
SCAN_COUNT=500
SAMPLE_LIMIT=1000
TOP_LIMIT=50


def ratio(numerator, denominator):
    return {'value':numerator/denominator if denominator else None, 'numerator':numerator,
            'denominator':denominator, 'status':'measured' if denominator else 'unconfirmed',
            'reason':None if denominator else 'no_observations'}


def keys(state, pattern):
    cursor=0;result=[]
    while True:
        cursor,page=state.run(lambda p:p.scan(cursor,match=state.key(pattern),count=SCAN_COUNT))[0]
        result.extend(page)
        if cursor==0:return sorted(set(result))


def stats(state):
    names=['metrics:requests','metrics:cache:hit','metrics:cache:miss','bandit:global:impressions']
    names += ['events:count:'+e for e in EVENT_TYPES]+['metrics:ai_calls:'+p for p in POINTS]
    names += ['metrics:ai_result:'+p+':'+s for p in POINTS for s in ('ok','fail','cache')]
    raw=state.run(lambda p:p.mget([state.key(k) for k in names]))[0]
    counts={k:int(v) if v is not None else 0 for k,v in zip(names,raw)}
    timing={}
    for key in keys(state,'metrics:latency:*'):
        values=[float(v) for v in state.run(lambda p:p.lrange(key,0,SAMPLE_LIMIT-1))[0]]
        timing[key.split('metrics:latency:',1)[1]]={'p50_ms':float(np.percentile(values,50)) if values else None,
            'p95_ms':float(np.percentile(values,95)) if values else None,'sample_count':len(values),
            'max_ms':max(values) if values else None,'window':'latest <=1000 completions; timestamps unavailable'}
    attempts={p:counts['metrics:ai_calls:'+p] for p in POINTS}
    failures={p:counts['metrics:ai_result:'+p+':fail'] for p in POINTS}
    events={e:counts['events:count:'+e] for e in EVENT_TYPES}
    image_errors=state.run(lambda p:p.scard(state.key('catalog:image_errors')))[0]
    config=configuration();run=config.get('AI_RUN_ID');day=datetime.now(timezone.utc).strftime('%Y%m%d')
    ledger_keys=['ai:run:'+str(run)+':generation','ai:run:'+str(run)+':embedding','ai:daily:'+day,
                 'ai:run:connection-20261117:generation','ai:run:connection-20261117:embedding']
    ledger_values=state.run(lambda p:p.mget([state.key(k) for k in ledger_keys]))[0]
    usage={'run_id':run,'generation_limit':config.get('AI_RUN_GENERATION_LIMIT'),'embedding_limit':config.get('AI_RUN_EMBEDDING_LIMIT'),
           'daily_limit':config.get('AI_DAILY_LIMIT'),'daily_basis':'UTC','observed_keys':dict(zip(ledger_keys,[int(v) if v is not None else None for v in ledger_values])),
           'note':'missing ledger is unknown here, not reset; session and daily limits both apply; count limits are not money caps'}
    for index,kind in enumerate(('generation','embedding')):
        value=ledger_values[index];limit=int(config.get('AI_RUN_'+kind.upper()+'_LIMIT',0))
        usage[kind+'_remaining_by_reservation_policy']=max(0,limit-int(value or 0))
    usage['daily_remaining_by_reservation_policy']=max(0,int(config.get('AI_DAILY_LIMIT',0))-int(ledger_values[2] or 0))
    usage['absence_policy']='reservation Lua treats a never-created counter as zero; observed_keys still preserves null'
    return {'observation':observations(state),'ai_usage':usage,'observed_at':datetime.now(timezone.utc).isoformat(),'scope':'current Redis namespace lifetime cumulative',
            'namespace':state.prefix,'period_start':None,'period_start_reason':'historical counters have no start timestamp',
            'events':events,'event_total':sum(events.values()),'requests':counts['metrics:requests'],
            'impressions':counts['bandit:global:impressions'],'latency':timing,'image_errors':image_errors,
            'cache_hit_rate':ratio(counts['metrics:cache:hit'],counts['metrics:cache:hit']+counts['metrics:cache:miss']),
            'ai_calls':attempts,'ai_failures':failures,'ai_failure_rate':ratio(sum(failures.values()),sum(attempts.values())),
            'ai_calls_per_request':ratio(sum(attempts.values()),counts['metrics:requests']),
            'ai_cache_hits':{p:counts['metrics:ai_result:'+p+':cache'] for p in POINTS},
            'missing_counter_keys':[k for k,v in zip(names,raw) if v is None],
            'synthetic_notice':'sim-* and dash-* users are demonstrations, not real-user outcomes'}


def recent(state):
    rows=state.run(lambda p:p.lrange(state.key('events:recent'),0,SAMPLE_LIMIT-1))[0]
    return {'events':[json.loads(r) for r in rows], 'limit':SAMPLE_LIMIT}


def bandit_top(state):
    found=keys(state,'bandit:item:*');items={}
    for offset in range(0,len(found),SCAN_COUNT):
        batch=found[offset:offset+SCAN_COUNT]
        rows=state.run(lambda p:[p.hgetall(k) for k in batch])
        for key,row in zip(batch,rows):
            items[key.rsplit(':',1)[1]]={k:float(row.get(k,0)) for k in ('impressions','clicks','reward')}
    total=int(state.run(lambda p:p.get(state.key('bandit:global:impressions')))[0] or 0)
    scores=ucb_values(Snapshot(items,total),items)
    rows=[dict(item_id=k,**v,ucb=scores[k]) for k,v in items.items()]
    return {'by_impressions':sorted(rows,key=lambda r:(-r['impressions'],r['item_id']))[:TOP_LIMIT],
            'by_clicks':sorted(rows,key=lambda r:(-r['clicks'],r['item_id']))[:TOP_LIMIT],
            'item_count':len(rows),'global_impressions':total,'calculation':'rec_models.bandit_store.ucb_values'}


def ct_status(state):
    names=['event_count','last_retrain_count','model_version','last_eval','eval_state','last_check']
    raw=state.run(lambda p:p.mget([state.key('ct:'+k) for k in names]))[0]
    result={k:json.loads(v) if v is not None else None for k,v in zip(names,raw)}
    result['alerts']=[json.loads(v) for v in state.run(lambda p:p.lrange(state.key('ct:alerts'),0,99))[0]]
    result['version_kind']='logical CT event interval; not catalog or trained model'
    return result
