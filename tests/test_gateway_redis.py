"""Real Redis Lua regression tests, isolated by a unique prefix and never FLUSHed."""
import os
import unittest
import time
from uuid import uuid4
import redis
from common.redis_state import RedisState
from rec_models.bandit_store import BanditStore
from api_gateway.features import Features
from common.ai_gateway import Gateway,AIUnavailable
from common.ai_policy import AIPolicy,request_policy
from tests.test_ai_gateway import CONFIG


@unittest.skipUnless(os.environ.get('M4_TEST_REDIS_URL'),'isolated Redis URL required')
class RedisFeatureTests(unittest.TestCase):
    def test_session_survives_new_client_and_daily_key_rollover(self):
        from common.ai_gateway import RESERVE_LUA
        from common.redis_state import RedisState
        run='ai:run:persistent:generation'
        for i in range(2):
            self.assertEqual(self.state.eval(RESERVE_LUA,[f'request:{i}','day:before','calls',run],[2,300,172800,2]),1)
        fresh=RedisState(self.state.bandit)
        self.assertEqual(fresh.eval(RESERVE_LUA,['request:next','day:after','calls',run],[2,300,172800,2]),0)
        self.assertEqual(self.client.get(self.state.key(run)),'2')
        self.assertEqual(self.client.ttl(self.state.key(run)),-1)
        self.assertIsNone(self.client.get(self.state.key('day:after')))

    def test_run_generation_cap_shared_across_a4_a5_without_resetting_metrics(self):
        self.client.set(self.state.key('ai:run:bounded:generation'),11)
        self.client.set(self.state.key('metrics:ai_calls:A4'),17)
        config={**CONFIG,'AI_RUN_ID':'bounded','AI_RUN_GENERATION_LIMIT':'12','AI_RUN_EMBEDDING_LIMIT':'6'}
        gateway=Gateway(self.state,config,lambda *a:{'ok':True})
        with request_policy(AIPolicy('run-a4',frozenset(['A4']),time.time()+5,2)):
            gateway.complete_json('one',{'type':'object'})
            gateway.complete_json('one',{'type':'object'})
        with request_policy(AIPolicy('run-a5',frozenset(['A5']),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.generate('A5','two',{'type':'object'})
        self.assertEqual(self.client.get(self.state.key('ai:run:bounded:generation')),'12')
        self.assertEqual(self.client.get(self.state.key('metrics:ai_calls:A4')),'18')
        self.assertIsNone(self.client.get(self.state.key('metrics:ai_calls:A5')))

    def setUp(self):
        self.client=redis.Redis.from_url(os.environ['M4_TEST_REDIS_URL'],decode_responses=True)
        self.state=RedisState(BanditStore(self.client,'test-'+uuid4().hex+':'))
        self.features=Features(self.state)
    def test_search_event_without_item(self):
        event={'user_id':'u','event_type':'search','item_id':None,'query':'슬랙스','event_id':'e','request_id':'search-reference'}
        self.assertEqual(self.features.event(event,None,'http-new'),1)
        self.assertEqual(self.features.event(event,None,'http-retry'),0)
        self.assertEqual(self.client.llen(self.state.key('events:recent')),1)
        self.assertEqual(self.features.read('u')['feature_version'],0)
    def test_ratio_only_save_preserves_confirmed_preferences_after_pending_expires(self):
        prefs={'target_audience':'women','preferred_fit':'over'}
        self.features.select('u',{'first':100},{'top':2},prefs)
        self.features.select('u',{'second':100},{'pants':3},{})
        actual=self.features.read('u')
        self.assertEqual(actual['preferences'],prefs)
        self.assertEqual(actual['persona_scores'],{'second':100})
        self.assertEqual(actual['feature_version'],2)
    def test_rewards_features_and_impressions_are_distinct(self):
        item={'category_l1':'pants','category_l2':'슬랙스'}
        self.features.impressions('u',['id','id'],'response')
        self.features.impressions('u',['id'],'response')
        for kind in ('view','click','cart','purchase','outfit_pick'):
            event={'user_id':'u','event_type':kind,'item_id':'id','event_id':kind}
            self.features.event(event,item,'http-'+kind)
            self.features.event(event,item,'http-retry-'+kind)
        self.assertEqual(self.client.hgetall(self.state.key('bandit:item:id')),{'impressions':'2','clicks':'4','reward':'9.05'})
        features=self.features.read('u')
        self.assertEqual(features['recent_clicks'],['id'])
        self.assertEqual(features['session_interest'],{'pants':8.0,'슬랙스':8.0})
        self.assertEqual(features['feature_version'],4)
    def test_real_lua_request_cap_cache_and_daily_counter_difference(self):
        calls=[];gateway=Gateway(self.state,{**CONFIG,'AI_DAILY_LIMIT':'2'},lambda *a:calls.append(a) or [1.0]*768)
        counter=self.state.key('metrics:ai_calls:A3')
        before=int(self.client.get(counter) or 0)
        with request_policy(AIPolicy('same-http-id',frozenset(['A3']),time.time()+5,2)):
            gateway.embed_text('one');gateway.embed_text('one');gateway.embed_text('two')
        with request_policy(AIPolicy('same-http-id',frozenset(['A3']),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text('three')
        with request_policy(AIPolicy('different-http-id',frozenset(['A3']),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text('four')
        self.assertEqual(int(self.client.get(counter))-before,2)
        self.assertEqual(len(calls),2)
        self.assertEqual(self.client.get(self.state.key('metrics:ai_result:A3:cache')),'1')
