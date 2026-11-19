"""Pure SPEC 11.3 comparisons. No observations is not a threshold violation."""
LATENCY_MS=300
CACHE_RATE=.20
AI_FAILURE_RATE=.30
IMAGE_ERRORS=50
EVENT_INTERVAL=10000


def alerts(stats):
    result=[]
    for endpoint,row in stats.get('latency',{}).items():
        value=row.get('p95_ms')
        if value is not None and value>LATENCY_MS:result.append({'kind':'latency','endpoint':endpoint,'value':value,'threshold':LATENCY_MS,'operator':'>'})
    for key,threshold,op in (('cache_hit_rate',CACHE_RATE,'<'),('ai_failure_rate',AI_FAILURE_RATE,'>')):
        value=stats.get(key,{}).get('value')
        if value is not None and (value<threshold if op=='<' else value>threshold):
            result.append({'kind':key,'value':value,'threshold':threshold,'operator':op})
    if stats.get('image_errors') is not None and stats['image_errors']>IMAGE_ERRORS:
        result.append({'kind':'image_errors','value':stats['image_errors'],'threshold':IMAGE_ERRORS,'operator':'>'})
    return result
