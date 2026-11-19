"""Run inside gateway: read-only shared session/day counters, never secrets."""
import json
from datetime import datetime,timezone
from common.ai_gateway import configuration,public_configuration
from common.redis_state import RedisState

def status():
    config=configuration();s=RedisState();day=datetime.now(timezone.utc).strftime('%Y%m%d')
    keys=[f"ai:run:{config.get('AI_RUN_ID')}:{kind}" for kind in ('generation','embedding')]+['ai:daily:'+day]
    raw=s.run(lambda p:p.mget([s.key(k) for k in keys]))[0]
    limits=[int(config.get('AI_RUN_GENERATION_LIMIT',0)),int(config.get('AI_RUN_EMBEDDING_LIMIT',0)),int(config.get('AI_DAILY_LIMIT',0))]
    return {'at':datetime.now(timezone.utc).isoformat(),'configuration':public_configuration(),
            'usage':[{'key':k,'used':int(v or 0),'counter_present':v is not None,'limit':limit,'remaining':max(0,limit-int(v or 0))} for k,v,limit in zip(keys,raw,limits)]}

if __name__=='__main__':print(json.dumps(status(),ensure_ascii=False))
