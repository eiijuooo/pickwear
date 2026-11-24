"""Isolated search presentation contracts; transport never leaves MockTransport."""
import unittest
import base64
import io
from types import SimpleNamespace
from unittest.mock import patch
import httpx
from PIL import Image
from common.ai_gateway import AIUnavailable
from common.schema import ParsedQuery
from api_gateway.transport import InternalClient, DependencyUnavailable, SearchUnavailable
from api_gateway.service import GatewayService, GatewayError, Work
from search_engine.engine import SearchEngine, SearchFailure
from search_engine.filters import rank_candidates
from search_engine.config import DEFAULT_MODES
from tests.test_search_core import item
from common.redis_state import StateUnavailable


def photo():
    out = io.BytesIO()
    Image.new('RGB', (20, 20)).save(out, format='PNG')
    return base64.b64encode(out.getvalue()).decode()


class ConditionSummaryTests(unittest.TestCase):
    def test_joint_filter_and_rank_only_have_identical_score_semantics(self):
        parsed = ParsedQuery(raw='', category_l1='pants', colors=['black']).model_dump()
        catalog = SimpleNamespace(items={'001': item(), '002': item('002', color='white')})
        candidates = [{'item_id':key, 'vector_score':.5, 'keyword_score':0} for key in catalog.items]
        for mode, expected_filter in [('soft', {}), ('filter', {'category_l1':'pants','colors':['black']})]:
            rows, detail = rank_candidates(candidates, catalog, parsed, {**DEFAULT_MODES,'COLOR_MAIN':mode}, 1, 'vector')
            self.assertEqual(detail['conditions']['filters'], expected_filter)
            self.assertEqual(detail['conditions']['ranking'], {'category_l1':'pants','colors':['black']})
            self.assertEqual(rows[0]['item_id'], '001')
            self.assertEqual(rows[0]['score'], .75)

    def test_relaxation_does_not_claim_gender_or_season_still_filters(self):
        parsed = ParsedQuery(raw='', gender='women', season=['summer'], price_max=60000).model_dump()
        catalog = SimpleNamespace(items={'001': item()})
        _, detail = rank_candidates([{'item_id':'001','vector_score':.5,'keyword_score':0}], catalog,
            parsed, {**DEFAULT_MODES,'SEASON':'filter'}, 2, 'vector')
        self.assertEqual(detail['relaxed'], ['season','gender'])
        self.assertEqual(detail['conditions']['filters'], {'price_max':60000})

    def test_off_attribute_is_not_claimed_as_rank_signal(self):
        parsed = ParsedQuery(raw='', colors=['black'], fit='slim').model_dump()
        catalog = SimpleNamespace(items={'001': item()})
        _, detail = rank_candidates([{'item_id':'001','vector_score':.5,'keyword_score':0}], catalog,
            parsed, {**DEFAULT_MODES,'COLOR_MAIN':'off','FIT':'off'}, 1, 'vector')
        self.assertEqual(detail['conditions']['ranking'], {})
        self.assertEqual(detail['conditions']['ignored'], {'colors':['black'],'fit':'slim'})

    def test_photo_failure_sanitizes_reason_and_preserves_actual_category(self):
        for reason, public in [('ai_call_limit','ai_call_limit'),('permission','permission'),
                               ('timeout','timeout'),('secret detail with key','embedding_unavailable')]:
            class AI:
                def embed_image(self, value): raise AIUnavailable(reason)
            engine = SearchEngine(SimpleNamespace(ids=['001']), ai=AI(), ai_disabled=False)
            with self.assertRaises(SearchFailure) as caught: engine.search({'image_base64':photo()})
            q4 = next(t for t in caught.exception.trace if t['stage']=='Q4')
            self.assertEqual(q4['failure_reason'], public)
            self.assertEqual(q4['input_types'], ['image'])
            self.assertEqual(q4['vector_inputs'], [])
            self.assertNotIn('secret', str(caught.exception.trace))


class PhotoFailureBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.blocks = [patch.object(httpx.HTTPTransport,'handle_request',side_effect=AssertionError('network forbidden')),
                       patch.object(httpx.AsyncHTTPTransport,'handle_async_request',side_effect=AssertionError('network forbidden'))]
        for block in self.blocks: block.start(); self.addCleanup(block.stop)

    async def test_photo_failure_preserves_first_reason_without_disabled_retry(self):
        calls = []

        async def handler(request):
            calls.append(request)
            return httpx.Response(503, json={
                'catalog_version': 'v', 'error': 'image_embedding_unavailable',
                'trace': [{'stage': 'Q4', 'status': 'fallback', 'failure_reason': 'ai_call_limit'}]})

        client = InternalClient()
        await client.client.aclose()
        client.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            with self.assertRaises(DependencyUnavailable) as caught:
                await client.call('http://isolated', '/search', {}, 'v', 'request', 3)
            self.assertEqual(len(calls), 1, 'terminal photo failure must retain first cause')
            self.assertEqual(caught.exception.details['trace'][0]['failure_reason'], 'ai_call_limit')
        finally:
            await client.client.aclose()

    async def test_gateway_preserves_search_failure_trace_and_shared_counter(self):
        class State:
            def get(self,key): return 1
        class Images:
            def upload(self,image): return 'isolated-upload'
        class Client:
            async def call(self,*args,**kwargs):
                raise SearchUnavailable({'error':'image_embedding_unavailable','trace':[
                    {'stage':'Q4','status':'fallback','failure_reason':'permission'}]})
        catalog=SimpleNamespace(version='v')
        service=GatewayService(catalog, {}, State(), Images(), Client())
        work=Work('isolated-photo')
        with patch('api_gateway.service.ai_gateway.configuration',return_value={'AI_DISABLED':'0'}):
            with self.assertRaises(GatewayError) as caught:
                await service.search({'image_base64':photo()},work)
        self.assertEqual(caught.exception.status,503)
        self.assertEqual(caught.exception.error,'image_embedding_unavailable')
        self.assertEqual(caught.exception.details['ai']['provider_calls'],1)
        self.assertEqual(next(t for t in work.pipe.trace if t['stage']=='Q4')['failure_reason'],'permission')

    async def test_real_asgi_search_to_gateway_keeps_failure_envelope(self):
        from api_gateway.app import create_app as gateway_app
        from search_engine.app import create_app as search_app
        class AI:
            def embed_image(self,value): raise AIUnavailable('ai_call_limit')
        class State:
            def get(self,key): return 0
            def run(self,*args): raise StateUnavailable('isolated metrics disabled')
        class Images:
            def upload(self,value): return 'isolated-upload'
        catalog=SimpleNamespace(version='v',ids=['001'])
        engine=SearchEngine(catalog,ai=AI(),ai_disabled=False)
        client=InternalClient();await client.client.aclose()
        client.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=search_app(engine)))
        service=GatewayService(catalog,{},State(),Images(),client)
        try:
            with patch('api_gateway.service.ai_gateway.configuration',return_value={'AI_DISABLED':'0'}), \
                 patch('api_gateway.app.configuration',return_value={'AI_DISABLED':'0'}):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway_app(service)),base_url='http://isolated') as browser:
                    response=await browser.post('/api/search',json={'query':'','image_base64':photo()})
            self.assertEqual(response.status_code,503)
            body=response.json()
            self.assertTrue(body['request_id'])
            self.assertEqual(body['catalog_version'],'v')
            self.assertEqual(body['error'],'image_embedding_unavailable')
            self.assertEqual(next(t for t in body['trace'] if t['stage']=='Q4')['failure_reason'],'ai_call_limit')
            self.assertEqual(body['ai']['provider_calls'],0)
        finally: await client.client.aclose()
