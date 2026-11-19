import json,unittest
from pathlib import Path
from unittest.mock import patch
from api_gateway.service import GatewayService,Work
from api_gateway.outfit_service import budget_set,swap
from api_gateway.transport import DependencyUnavailable
from common.redis_state import StateUnavailable
from common.schema import ParsedQuery
from rec_models.catalog import RecCatalog
from tests.test_gateway_rules import State,Features

ROOT=Path(__file__).resolve().parents[1]
class OutfitServiceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=RecCatalog(ROOT/'data',ROOT/'persona/persona_registry.json')
        cls.registry=json.loads((ROOT/'persona/persona_registry.json').read_text(encoding='utf-8'))
    async def service(self,failed=()):
        svc=GatewayService(self.catalog,self.registry,State(),None);svc.features=Features()
        await svc.client.client.aclose();calls=[]
        class Client:
            async def call(inner,url,path,payload,*args,**kwargs):
                calls.append((path,payload,kwargs));self.assertFalse(kwargs['ai_allowed'])
                if path in failed:raise DependencyUnavailable('isolated_fault')
                if path=='/recommend':return svc.fallback(payload)
                if path=='/cross-similarity':return {'similarities':{}}
                result=svc.fallback({'user_id':'u','top_n':50})
                return {'results':result['recommendations'],'parsed_query':ParsedQuery(raw='셔츠').model_dump()}
        svc.client=Client();return svc,calls
    async def test_query_internal_search_and_cross_deny_ai(self):
        svc,calls=await self.service()
        result=await budget_set(svc,{'user_id':'u','budget':200000,'set_count':3,'query':'셔츠','target_audience':'all'},Work('query'))
        self.assertTrue(result['sets']);self.assertIn('/search',[c[0] for c in calls])
        self.assertTrue(all(c[2]['ai_allowed'] is False for c in calls))
    async def test_search_and_cross_failure_fallback(self):
        svc,calls=await self.service(('/search','/cross-similarity'));work=Work('search_down')
        result=await budget_set(svc,{'user_id':'u','budget':200000,'set_count':3,'query':'셔츠','target_audience':'all'},work)
        self.assertTrue(result['sets']);self.assertIn('search',work.degraded)
        self.assertTrue(any(t.get('note')=='cross_similarity_unavailable_empty_matrix' for t in work.pipe.trace))
    async def test_rec_failure_uses_published_persona_fallback(self):
        svc,calls=await self.service(('/recommend',));work=Work('rec_down')
        result=await budget_set(svc,{'user_id':'u','budget':200000,'target_audience':'women'},work)
        self.assertTrue(result['sets']);self.assertIn('rec',work.degraded)
        self.assertTrue(all(r['gender'] in ('women','unisex') for s in result['sets'] for r in s))
    async def test_redis_failure_returns_sets_without_storing_success(self):
        svc,calls=await self.service();work=Work('redis_down')
        with patch.object(svc.features,'read',side_effect=StateUnavailable()),patch.object(svc.state,'set',side_effect=StateUnavailable()):
            result=await budget_set(svc,{'user_id':'u','budget':200000,'target_audience':'all'},work)
        self.assertTrue(result['sets']);self.assertIn('redis',work.degraded)
        self.assertTrue(any(t.get('note')=='not_stored' for t in work.pipe.trace))
    async def test_swap_cache_hit_and_feature_version_invalidation(self):
        svc,calls=await self.service();p={'user_id':'u','budget':200000,'target_audience':'all'}
        result=await budget_set(svc,p,Work('build'));ids=[r['item_id'] for r in result['sets'][0]]
        calls.clear();args={**p,'item_ids':ids,'swap_slot':'bottom','exclude_item_ids':[],'limit':6}
        await swap(svc,args,Work('swap'));self.assertNotIn('/recommend',[c[0] for c in calls])
        svc.features.version+=1;calls.clear();await swap(svc,args,Work('new_version'))
        self.assertIn('/recommend',[c[0] for c in calls])
