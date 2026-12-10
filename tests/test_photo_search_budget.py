"""Photo budget integration, unchanged ordinary path and bounded provider calls."""
import asyncio
import base64
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
from api_gateway.service import GatewayService, Work
from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import CURRENT, request_policy, search_policy
from common.photo_search_policy import applies
from search_engine.app import create_app
from tests.test_ai_gateway import CONFIG, Ledger
from tests.test_photo_attributes import VALUE
from tests.test_photo_color import photo
from search_engine.photo_contract import PROMPT, SCHEMA


class PhotoBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_gateway_only_extends_flagged_photo_search(self):
        service = GatewayService.__new__(GatewayService)
        service.catalog = SimpleNamespace(version='test')
        service.search_url = service.rec_url = 'http://isolated'
        service.client = SimpleNamespace(call=AsyncMock(return_value={'trace': []}))
        for flag, which, path, payload, expected in [
            ('off','search','/search',{'image_base64':'photo'},3),
            ('on','search','/search',{'query':'니트'},3),
            ('on','search','/search',{'image_base64':'photo'},12),
            ('on','search','/cross-similarity',{'image_base64':'photo'},3),
            ('on','rec','/recommend',{'image_base64':'photo'},2),
        ]:
            with patch.dict('os.environ', {'PHOTO_COLOR_RERANK': flag}):
                await service.internal(which,path,payload,Work('budget'))
            self.assertEqual(service.client.call.call_args.args[5],expected)

    async def test_search_http_obeys_upstream_deadline_and_retry_denial(self):
        observed=[]
        def run(payload):
            p=CURRENT.get();observed.append((p.max_calls,p.remaining(),p.allowed))
            return {'results':[],'trace':[]}
        engine=SimpleNamespace(catalog=SimpleNamespace(version='test'),search=run)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(engine)),base_url='http://test') as client:
            with patch.dict('os.environ',{'PHOTO_COLOR_RERANK':'on'}):
                response=await client.post('/search',json={'image_base64':'photo'},headers={'X-Deadline-Unix':str(time.time()+2),'X-AI-Allow':'0'})
                self.assertEqual(response.status_code,200)
                self.assertEqual(observed[-1][0],4)
                self.assertLessEqual(observed[-1][1],1.4)
                self.assertFalse(observed[-1][2])
                await client.post('/search',json={'query':'니트'})
                self.assertEqual(observed[-1][0],3)
                self.assertLessEqual(observed[-1][1],2.4)
                await client.post('/search',json={'image_base64':'photo'})
                self.assertEqual(observed[-1][0],4)
                self.assertGreater(observed[-1][1],10)

    def test_new_photo_provider_cap_cache_and_ordinary_timeout(self):
        calls=[]
        def provider(kind,model,payload,schema,seconds):
            calls.append((kind,seconds))
            return VALUE if kind=='generate_photo' else [1.0]*768
        ledger=Ledger();gateway=Gateway(ledger,CONFIG,provider)
        with request_policy(search_policy('photo-four',photo=True)):
            gateway.embed_text('first')
            gateway.embed_image(photo())
            gateway.observe_photo(photo(),PROMPT,SCHEMA)
            gateway.embed_text('fourth')
            with self.assertRaises(AIUnavailable):gateway.embed_text('fifth')
            gateway.observe_photo(photo(),PROMPT,SCHEMA)
        self.assertEqual(len(calls),4)
        self.assertGreater(next(s for k,s in calls if k=='generate_photo'),5)
        self.assertTrue(all(s<=3 for k,s in calls if k.startswith('embed')))
        self.assertEqual(ledger.values['ai:request:photo-four:calls'],4)
        with patch.dict('os.environ',{'PHOTO_COLOR_RERANK':'invalid'}):
            self.assertFalse(applies({'image_base64':'photo'}))
        gateway.close()


if __name__=='__main__':unittest.main()
