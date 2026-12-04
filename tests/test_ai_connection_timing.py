"""Provider timing is diagnostic only and must not change output or budgets."""
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import patch
import httpx2
from common.ai_gateway import Gateway, PROVIDER_TIMING, AIUnavailable,prepare_sdk,sdk_modules
from common.ai_policy import AIPolicy, request_policy
from tests.test_ai_gateway import CONFIG, Ledger


class ConnectionTimingTests(unittest.TestCase):
    def test_client_reused_with_individual_deadlines_and_no_hidden_retry(self):
        genai,types=sdk_modules();factory=Mock(wraps=genai.Client);wire=[]
        def transport(self,request):
            wire.append(request.extensions['timeout']['read'])
            return httpx2.Response(200,request=request,json={'candidates':[{'content':{'parts':[{'text':'["ok"]'}]}}]})
        gateway=Gateway(Ledger(),CONFIG)
        with patch('common.ai_gateway.sdk_modules',return_value=(SimpleNamespace(Client=factory),types)),patch('httpx2.HTTPTransport.handle_request',transport),patch('socket.getaddrinfo',side_effect=AssertionError('offline DNS blocked')):
            for timeout in (1.2,.4):
                self.assertEqual(gateway.provider_call('generate','gemini-3.1-flash-lite','offline',{'type':'array','items':{'type':'string'}},timeout).value,['ok'])
            self.assertEqual(factory.call_count,1)
            self.assertEqual(wire,[1.2,.4])
            gateway.close()

    def test_sdk_preparation_import_only_and_disabled_skip(self):
        with patch('common.ai_gateway.configuration',return_value={'AI_DISABLED':'1'}),patch('common.ai_gateway.sdk_modules') as modules:
            self.assertEqual(prepare_sdk(),'disabled');modules.assert_not_called()
        with patch('common.ai_gateway.configuration',return_value={'AI_DISABLED':'0'}),patch('socket.getaddrinfo',side_effect=AssertionError('offline DNS blocked')),patch('httpx2.HTTPTransport.handle_request',side_effect=AssertionError('offline transport blocked')):
            self.assertEqual(prepare_sdk(),'ready')

    def test_explicit_api_version_does_not_reuse_default_generation_cache(self):
        ledger=Ledger();calls=[]
        provider=lambda *a:calls.append(1) or {'ok':True}
        policy=AIPolicy('version-cache',frozenset(['A4']),time.time()+5,2)
        with request_policy(policy):
            Gateway(ledger,CONFIG,provider).complete_json('x',{'type':'object'})
            Gateway(ledger,{**CONFIG,'GENERATION_API_VERSION':'v1beta'},provider).complete_json('x',{'type':'object'})
        self.assertEqual(len(calls),2)

    def test_offline_sdk_timing_and_endpoint(self):
        wire=[]
        def transport(self,request):
            wire.append((request.url.host,request.url.path,request.headers.get('x-server-timeout')))
            return httpx2.Response(200,request=request,json={'candidates':[{'content':{'parts':[{'text':'["ok"]'}]}}]})
        timing={};PROVIDER_TIMING.value=timing
        try:
            with patch('httpx2.HTTPTransport.handle_request',transport),patch('socket.getaddrinfo',side_effect=AssertionError('offline DNS blocked')):
                result=Gateway(Ledger(),CONFIG).provider_call('generate','gemini-3.6-flash','offline',{'type':'array','items':{'type':'string'}},1)
        finally:PROVIDER_TIMING.value=None
        self.assertEqual(result.value,['ok'])
        self.assertEqual(wire,[('generativelanguage.googleapis.com','/v1/models/gemini-3.6-flash:generateContent',None)])
        keys=['sdk_import_ms','client_ready_ms','request_dispatch_ms','response_headers_ms','provider_completed_ms']
        self.assertEqual([timing[k] for k in keys],sorted(timing[k] for k in keys))

    def test_timeout_keeps_timing_without_fake_response_time(self):
        def provider(*args):
            PROVIDER_TIMING.value.update(client_ready_ms=3,request_dispatch_ms=4)
            raise TimeoutError('injected')
        ledger=Ledger();policy=AIPolicy('timing-timeout',frozenset(['A4']),time.time()+5,1)
        with request_policy(policy):
            with self.assertRaises(AIUnavailable):Gateway(ledger,CONFIG,provider).complete_json('x',{'type':'object'})
        record=policy.records[0]
        self.assertEqual(record['provider_timing'],{'client_ready_ms':3,'request_dispatch_ms':4})
        self.assertEqual(record['failure_category'],'timeout')
        self.assertNotIn('response_headers_ms',record['provider_timing'])
        self.assertEqual(record['provider_calls'],1)

    def test_validated_output_and_cache_keep_single_attempt(self):
        ledger=Ledger();calls=[]
        gateway=Gateway(ledger,CONFIG,lambda *a:calls.append(1) or {'fit':'regular'})
        schema={'type':'object','additionalProperties':False,'properties':{'fit':{'enum':['regular']}},'required':['fit']}
        policy=AIPolicy('timing-success',frozenset(['A4']),time.time()+5,1)
        with request_policy(policy):
            self.assertEqual(gateway.complete_json('x',schema),{'fit':'regular'})
            self.assertEqual(gateway.complete_json('x',schema),{'fit':'regular'})
        self.assertEqual(len(calls),1)
        self.assertGreaterEqual(policy.records[0]['validation_ms'],0)
        self.assertEqual(policy.records[1]['status'],'cache')
