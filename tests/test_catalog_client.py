"""Real ASGI route boundary: old browsers cannot merge new prices."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
from api_gateway.app import create_app
from common.redis_state import StateUnavailable


class CatalogClientTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, manifest, headers):
        def unavailable(*args):raise StateUnavailable()
        svc=SimpleNamespace(catalog=SimpleNamespace(version='new',manifest=manifest),
                            state=SimpleNamespace(run=unavailable))
        swap=AsyncMock(return_value={'alternatives':[]})
        with patch('api_gateway.app.outfit_service.swap',swap):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(svc)),base_url='http://test') as client:
                result=await client.post('/api/outfit/swap',headers=headers,json={
                    'user_id':'isolated','budget':200000,'item_ids':['pants','top'],'swap_slot':'top'})
        return result,swap.await_count

    async def test_old_tab_is_blocked_only_after_price_publication(self):
        headers={'sec-fetch-mode':'cors'}
        old,count=await self.call({},headers)
        self.assertEqual((old.status_code,count),(200,1))
        new,count=await self.call({'price_update':{'base_version':'old'}},headers)
        self.assertEqual((new.status_code,count),(409,0))
        self.assertTrue(new.json()['reload_required'])
        self.assertIn('새로고침',new.json()['error'])
        self.assertTrue(new.json()['request_id']);self.assertTrue(new.json()['trace'])
        self.assertEqual(new.json()['catalog_version'],'new')

    async def test_capable_browser_and_server_operator_remain_compatible(self):
        for headers in ({'origin':'https://customer','x-catalog-guard':'1'},{}):
            result,count=await self.call({'price_update':{'base_version':'old'}},headers)
            self.assertEqual((result.status_code,count),(200,1))
