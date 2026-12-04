import asyncio
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from api_gateway.onboarding import analyze,normalize,interests
from api_gateway.service import GatewayService,Work
from api_gateway.transport import DependencyUnavailable,VersionMismatch,InternalClient
from common import ai_gateway
from common.schema import RecommendRequest
from rec_models.catalog import RecCatalog
from search_engine.intent_cache import IntentCache
from common.redis_state import StateUnavailable
from rec_models.recommend_service import RecommendService
from rec_models.bandit_store import Snapshot

ROOT=Path(__file__).resolve().parents[1]


class State:
    def __init__(self):self.data={}
    def get(self,k):return copy.deepcopy(self.data.get(k))
    def set(self,k,v,t):self.data[k]=copy.deepcopy(v)
    def increment(self,k):pass


class Features:
    def __init__(self):self.version=0;self.recorded=set();self.count=0
    def read(self,user):return {"recent_clicks":[],"session_interest":{},"persona_scores":{},"feature_version":self.version,"preferences":{}}
    def impressions(self,user,ids,request_id):
        if request_id in self.recorded:return 0
        self.recorded.add(request_id);self.count+=len(ids);return 1


class GatewayRuleTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry=json.loads((ROOT/"persona/persona_registry.json").read_text(encoding='utf-8'))
        cls.catalog=RecCatalog(ROOT/"data",ROOT/"persona/persona_registry.json")
    def test_onboarding_rules_defaults_and_confirmation_interest(self):
        result=analyze({"fit_pref":"regular","color_pref":"neutral","price_pref":"low","newness_pref":"basic"},self.registry)
        self.assertEqual(result['persona_scores']['practical'],47)
        self.assertEqual(result['persona_scores']['basic'],13)
        self.assertEqual(result['persona_scores']['value'],40)
        self.assertEqual(sum(result['persona_scores'].values()),100)
        defaults=normalize({},self.registry)
        self.assertEqual(defaults['practical'],35)
        self.assertEqual(interests({'practical':100},self.registry),{'top':8,'pants':8,'슬랙스':5})
        with patch.object(ai_gateway,'complete_json',side_effect=AssertionError('keywords must not use AI')):
            self.assertEqual(analyze({'description':'출근 미니멀'},self.registry)['persona_scores']['practical'],100)
            repeated=analyze({'description':'출근 출근 할인'},self.registry)['persona_scores']
            self.assertEqual(repeated['practical'],67);self.assertEqual(repeated['value'],33)
    def test_rule_intent_cache_hit_and_redis_bypass(self):
        state=State();cache=IntentCache(state,'v1')
        first,info=cache.parse('검정 와이드 슬랙스');self.assertEqual(info['cache_status'],'miss')
        second,info=cache.parse('검정 와이드 슬랙스');self.assertEqual(info['source'],'cache')
        self.assertEqual(first,second);self.assertEqual(second[0]['colors'],['black'])
        self.assertIsNone(second[0]['fit']);self.assertIn('와이드',second[0]['residual'])
        with patch.object(state,'get',side_effect=StateUnavailable()):
            third,info=cache.parse('검정 와이드 슬랙스')
        self.assertEqual(first,third);self.assertEqual(info['cache_status'],'bypass')
    async def test_cache_metadata_feature_version_and_impression_owner(self):
        svc=GatewayService(self.catalog,self.registry,State(),None);svc.features=Features()
        class Client:
            calls=0
            async def call(inner,*args,**kwargs):
                inner.calls+=1;payload=args[2]
                self.assertFalse(payload['record_impressions'])
                result=svc.fallback(payload)
                return {**result,'trace':[{'stage':'R1','source':'rule'}],'catalog_version':self.catalog.version,'request_id':'internal-old',
                        'internal_timing':{'http_roundtrip_ms':125,'upstream_request_id':'internal-old'},'internal_attempts':1}
        svc.client=Client();a=Work('a');b=Work('b')
        first=await svc.recommend({'user_id':'u','top_n':3},a)
        second=await svc.recommend({'user_id':'u','top_n':3},b)
        self.assertFalse(first['cache_hit']);self.assertTrue(second['cache_hit']);self.assertEqual(svc.client.calls,1)
        self.assertEqual(first['applied_persona_scores'],self.registry['onboarding']['default_scores'])
        self.assertEqual(second['applied_persona_scores'],first['applied_persona_scores'])
        self.assertNotIn('R1',[t['stage'] for t in b.pipe.trace]);self.assertNotIn('request_id',second)
        self.assertNotIn('internal_timing',second)
        self.assertNotIn('internal_attempts',second)
        self.assertEqual(second['cache_origin']['scope'],'cache_creation_only')
        self.assertEqual(second['cache_origin']['transport']['internal_timing']['upstream_request_id'],'internal-old')
        self.assertEqual(first['recommendations'],second['recommendations'])
        self.assertNotIn('rec',[t['stage'] for t in b.pipe.trace])
        self.assertEqual(svc.features.count,6)
        await svc.impressions('u',second['recommendations'],b);self.assertEqual(svc.features.count,6)
        svc.features.version+=1
        third=await svc.recommend({'user_id':'u','top_n':3},Work('c'))
        self.assertFalse(third['cache_hit']);self.assertEqual(svc.client.calls,2)
        self.assertEqual(third['persona_source'],'default')
        # Existing cached responses cannot cross publication boundaries.
        previous_version=self.catalog.version
        try:
            self.catalog.version=previous_version+'-next-policy'
            fourth=await svc.recommend({'user_id':'u','top_n':3,'freshness_weight':5},Work('d'))
            self.assertFalse(fourth['cache_hit']);self.assertEqual(svc.client.calls,3)
            fifth=await svc.recommend({'user_id':'u','top_n':3,'freshness_weight':0},Work('e'))
            self.assertTrue(fifth['cache_hit']);self.assertEqual(svc.client.calls,3)
            self.assertEqual(fourth['applied_weights'],fifth['applied_weights'])
            self.assertNotIn('freshness_weight',fifth['applied_weights'])
        finally:self.catalog.version=previous_version
    async def test_recommend_fallback_stays_gender_and_clicked_constrained(self):
        svc=GatewayService(self.catalog,self.registry,State(),None)
        payload={'user_id':'u','top_n':20,'target_audience':'women','recent_clicks':[self.catalog.ids[0]],'persona_scores':{}}
        rows=svc.fallback(payload)['recommendations']
        self.assertNotIn(self.catalog.ids[0],[r['item_id'] for r in rows])
        self.assertTrue(all(r['gender'] in ('women','unisex') for r in rows))
        subset=rows[:2]
        self.assertTrue({r['item_id'] for r in svc.fallback(payload,subset)['recommendations']}<={r['item_id'] for r in subset})
        await svc.client.client.aclose()
    async def test_internal_retry_runs_r5_twice_but_records_one_gateway_exposure(self):
        svc=GatewayService(self.catalog,self.registry,State(),None);svc.features=Features()
        await svc.client.client.aclose()
        class Bandit:
            reads=0;writes=0
            def snapshot(inner,ids):inner.reads+=1;return Snapshot({},available=True)
            def record_impressions(inner,*args):inner.writes+=1;return True
        bandit=Bandit();core=RecommendService(self.catalog,bandit)
        class Client:
            async def call(inner,*args,**kwargs):
                request=RecommendRequest.model_validate(args[2])
                core.recommend(request)  # first attempt completed R5, response was lost
                return {**core.recommend(request),'internal_attempts':2}
        svc.client=Client()
        result=await svc.recommend({'user_id':'retry-user','top_n':3},Work('one-http-request'))
        self.assertEqual(bandit.reads,2);self.assertEqual(bandit.writes,0)
        self.assertEqual(svc.features.count,len(result['recommendations']))
