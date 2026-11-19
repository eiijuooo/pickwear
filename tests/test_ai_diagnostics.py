import json,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import httpx2
from common.ai_errors import provider_error
from common.ai_gateway import Gateway,AIUnavailable
from common.ai_policy import request_policy,AIPolicy
from tests.test_ai_gateway import Ledger,CONFIG

class DiagnosticsTests(unittest.TestCase):
    def test_real_sdk_serialization_omits_server_deadline_preserves_client_limit(self):
        captures=[]
        def transport(self,request):
            body=json.loads(request.content)
            captures.append((request.headers.get('x-server-timeout'),request.extensions['timeout'],body['generationConfig']))
            return httpx2.Response(200,request=request,json={'candidates':[{'content':{'parts':[{'text':'["ok"]'}]}}]})
        with patch('httpx2.HTTPTransport.handle_request',transport),patch('socket.getaddrinfo',side_effect=AssertionError('offline')):
            result=Gateway(Ledger(),CONFIG).provider_call('generate','gemini-3.6-flash','offline',{'type':'array','items':{'type':'string'}},1.2)
        header,timeouts,options=captures[0]
        self.assertIsNone(header);self.assertLessEqual(timeouts['read'],1.2)
        self.assertEqual(options['thinkingConfig']['thinking_level'],'MINIMAL')
        self.assertIn('responseJsonSchema',options);self.assertEqual(result.value,['ok'])
    def test_error_fields_and_secret_redaction(self):
        secret='isolated-private-test-value'
        error=SimpleNamespace(code=400,status='INVALID_ARGUMENT',message=None,details={'error':{'message':'bad '+secret,
            'details':[{'fieldViolations':[{'field':'generationConfig.thinkingConfig','description':'unsupported'}]}]}})
        result=provider_error(error,[secret]);self.assertNotIn(secret,json.dumps(result))
        self.assertIn('generationConfig.thinkingConfig',result['fields']);self.assertEqual(result['status'],'INVALID_ARGUMENT')
    def test_local_sdk_validation_separate_from_http400(self):
        gateway=Gateway(Ledger(),CONFIG,lambda *args:(_ for _ in ()).throw(ValueError('invalid local config')))
        policy=AIPolicy('local',frozenset(['A4']),time.time()+5,1)
        with request_policy(policy):
            with self.assertRaises(AIUnavailable):gateway.complete_json('x',{'type':'object'})
        self.assertEqual(policy.records[0]['error_phase'],'local_sdk_validation')
    def test_q3_fallback_marks_degraded(self):
        from common.catalog import Catalog
        from search_engine.engine import SearchEngine
        catalog=Catalog(Path(__file__).resolve().parents[1]/'data')
        ai=SimpleNamespace(embed_text=lambda q:catalog.matrix[0],complete_json=lambda *a:(_ for _ in ()).throw(AIUnavailable('timeout')))
        result=SearchEngine(catalog,ai=ai,ai_disabled=False).search({'query':'차분하고 단정한 분위기의 셔츠'})
        self.assertIn('ai_interpretation',result['degraded'])
        self.assertEqual(next(t for t in result['trace'] if t['stage']=='Q3')['status'],'fallback')
