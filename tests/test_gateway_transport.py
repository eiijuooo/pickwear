import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import httpx
from api_gateway.transport import InternalClient,DependencyUnavailable,VersionMismatch


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def run_client(self,handler,seconds=.2):
        client=InternalClient();await client.client.aclose()
        client.client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        start=time.perf_counter()
        try:return await client.call('http://internal','/search',{'query':'셔츠'},'v','request',seconds)
        finally:
            self.request_elapsed=time.perf_counter()-start
            await client.client.aclose()
    async def test_retry_shares_deadline_request_identity_and_disallows_second_ai(self):
        calls=[]
        async def handler(request):
            calls.append(dict(request.headers))
            return httpx.Response(503 if len(calls)==1 else 200,json={'catalog_version':'v'})
        value=await self.run_client(handler)
        self.assertEqual(value['internal_attempts'],2)
        self.assertEqual([c['x-ai-allow'] for c in calls],['1','0'])
        self.assertEqual(calls[0]['x-deadline-unix'],calls[1]['x-deadline-unix'])
        self.assertEqual(calls[0]['x-request-id'],calls[1]['x-request-id'])
    async def test_expired_budget_cancels_active_transport(self):
        calls=[];cancelled=asyncio.Event()
        async def handler(request):
            calls.append(request)
            try:await asyncio.Future()
            except asyncio.CancelledError:cancelled.set();raise
        with self.assertRaises(DependencyUnavailable):
            await asyncio.wait_for(self.run_client(handler,.08),5)
        self.assertTrue(cancelled.is_set());self.assertEqual(len(calls),1)
    async def test_retry_receives_only_remaining_timeout(self):
        clock=iter([100.0,100.0,100.06]);timeouts=[];original=asyncio.wait_for
        async def handler(request):return httpx.Response(503,json={'catalog_version':'v'})
        async def measured(coroutine,timeout):
            timeouts.append(timeout);return await original(coroutine,timeout)
        with patch('api_gateway.transport.perf_counter',return_value=0),patch('api_gateway.transport.time',SimpleNamespace(time=lambda:next(clock))),patch('api_gateway.transport.asyncio.wait_for',side_effect=measured):
            with self.assertRaises(DependencyUnavailable):await self.run_client(handler,.08)
        self.assertEqual(len(timeouts),2)
        self.assertAlmostEqual(timeouts[0],.08);self.assertAlmostEqual(timeouts[1],.02)
    async def test_exhausted_wait_for_does_not_retry_on_positive_wall_remainder(self):
        calls=[]
        async def handler(request):calls.append(request);await asyncio.Future()
        async def expired(coroutine,timeout):
            task=asyncio.create_task(coroutine);await asyncio.sleep(0)
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
            raise asyncio.TimeoutError()
        with patch('api_gateway.transport.time',SimpleNamespace(time=lambda:100.0)),patch('api_gateway.transport.asyncio.wait_for',side_effect=expired):
            with self.assertRaises(DependencyUnavailable):await self.run_client(handler,.08)
        self.assertEqual(len(calls),1)
    async def test_version_mismatch_is_never_silently_combined(self):
        calls=[]
        async def handler(request):
            calls.append(request);return httpx.Response(200,json={'catalog_version':'other'})
        with self.assertRaises(VersionMismatch):await self.run_client(handler)
        self.assertEqual(len(calls),1)
    async def test_malformed_dependency_response_is_unavailable(self):
        async def handler(request):return httpx.Response(502,text='upstream error')
        with self.assertRaises(DependencyUnavailable):await self.run_client(handler)
