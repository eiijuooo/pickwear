"""Atomic feature/event updates and gateway-owned, request-idempotent impressions."""
import json
from rec_models.bandit_store import REWARDS

FEATURE_TTL=7*24*60*60
PERSONA_TTL=30*24*60*60
EVENT_ID_TTL=24*60*60
RECOMMEND_TTL=300
ONBOARDING_TTL=600
ONBOARDING_CACHE_TTL=3600
RECENT_CLICKS=20
RECENT_EVENTS=1000
INTEREST_DELTA={"click":1,"cart":2,"purchase":3,"outfit_pick":2}
EVENT_REWARDS={**REWARDS,"outfit_pick":REWARDS["cart"]}
EVENT_SCRIPT="""
if redis.call('EXISTS',KEYS[1])==1 then return 0 end
local e=cjson.decode(ARGV[1]);local prefix=ARGV[2];local u=prefix..'user:'..e.user_id..':'
if e.event_type=='click' then
 redis.call('LPUSH',u..'recent_clicks',e.item_id);redis.call('LTRIM',u..'recent_clicks',0,19)
 redis.call('EXPIRE',u..'recent_clicks',ARGV[3]);redis.call('INCR',u..'click_count');redis.call('EXPIRE',u..'click_count',ARGV[3])
end
local item_id=type(e.item_id)=='string' and e.item_id or ''
local b=prefix..'bandit:item:'..item_id
if e.delta>0 then
 for _,c in ipairs(e.categories) do redis.call('HINCRBYFLOAT',u..'session_interest',c,e.delta) end
 redis.call('EXPIRE',u..'session_interest',ARGV[3]);redis.call('INCR',u..'feature_version')
 redis.call('HINCRBY',b,'clicks',1)
end
if e.reward>0 then redis.call('HINCRBYFLOAT',b,'reward',e.reward) end
if e.event_type=='view' then redis.call('HINCRBY',b,'impressions',1);redis.call('INCR',prefix..'bandit:global:impressions') end
if e.event_type=='image_error' then redis.call('SADD',prefix..'catalog:image_errors',e.item_id) end
redis.call('LPUSH',prefix..'events:recent',ARGV[1]);redis.call('LTRIM',prefix..'events:recent',0,999)
redis.call('INCR',prefix..'events:count:'..e.event_type)
redis.call('SET',KEYS[1],'1','EX',ARGV[4]);return 1
"""
IMPRESSION_SCRIPT="""
if redis.call('EXISTS',KEYS[1])==1 then return 0 end
local ids=cjson.decode(ARGV[1]);local prefix=ARGV[2]
for _,id in ipairs(ids) do redis.call('HINCRBY',prefix..'bandit:item:'..id,'impressions',1) end
redis.call('INCRBY',prefix..'bandit:global:impressions',#ids)
local k=prefix..'bandit:user:'..ARGV[3]..':recent_impressions'
for _,id in ipairs(ids) do redis.call('LPUSH',k,id) end
redis.call('EXPIRE',k,ARGV[4]);redis.call('SET',KEYS[1],'1','EX',ARGV[5]);return 1
"""


class Features:
    def __init__(self,state):self.state=state
    def read(self,user):
        base="user:"+user+":"
        def build(p):
            p.lrange(self.state.key(base+"recent_clicks"),0,RECENT_CLICKS-1)
            p.hgetall(self.state.key(base+"session_interest"));p.hgetall(self.state.key(base+"persona_scores"))
            p.get(self.state.key(base+"feature_version"));p.get(self.state.key(base+"preferences"))
        clicks,interest,scores,version,prefs=self.state.run(build)
        return {"recent_clicks":clicks,"session_interest":{k:float(v) for k,v in interest.items()},
                "persona_scores":{k:float(v) for k,v in scores.items()},"feature_version":int(version or 0),
                "preferences":json.loads(prefs) if prefs else {}}
    def select(self,user,scores,interest,preferences):
        base="user:"+user+":"
        def build(p):
            for name,values,ttl in (("persona_scores",scores,PERSONA_TTL),("session_interest",interest,FEATURE_TTL)):
                key=self.state.key(base+name);p.delete(key)
                if values:p.hset(key,mapping=values);p.expire(key,ttl)
            preferences_key=self.state.key(base+"preferences")
            if preferences:
                p.set(preferences_key,json.dumps(preferences),ex=PERSONA_TTL)
            else:
                # Ratio-only select after the 10-minute onboarding record expires
                # must not erase the last confirmed audience/fit.
                p.expire(preferences_key,PERSONA_TTL)
            p.incr(self.state.key(base+"feature_version"))
        self.state.run(build)
    def event(self,event,item,http_id):
        record={**event,"http_request_id":http_id,"referenced_request_id":event.get("request_id"),
            "categories":[item["category_l1"],item["category_l2"]] if item else [],
            "delta":INTEREST_DELTA.get(event["event_type"],0),"reward":EVENT_REWARDS.get(event["event_type"],0)}
        token=event.get("event_id") or http_id
        return self.state.eval(EVENT_SCRIPT,[f"event:dedup:{event['user_id']}:{token}"],
            [json.dumps(record,ensure_ascii=False),self.state.prefix,FEATURE_TTL,EVENT_ID_TTL])
    def impressions(self,user,ids,request_id):
        return self.state.eval(IMPRESSION_SCRIPT,["impression:request:"+request_id],
            [json.dumps(list(dict.fromkeys(ids))),self.state.prefix,user,PERSONA_TTL,EVENT_ID_TTL])
