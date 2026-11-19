import json,tempfile,unittest
from pathlib import Path
import httpx
from evaluation.collector import Collector
from evaluation.request_accounting import request_counts
class AccountingTests(unittest.TestCase):
    def collect(self,handler,allow=True):
        with tempfile.TemporaryDirectory() as d:
            c=Collector(d,'v1','http://test','http://test','http://test','redis://127.0.0.1:1','test:')
            c.client.close();c.client=httpx.Client(transport=httpx.MockTransport(handler))
            try:
                try:c.call('gateway','/api/search',{'query':'test'},allow_failure=allow)
                except (httpx.HTTPError,ValueError,RuntimeError):pass
                self.assertEqual(c.requests,1)
            finally:c.close()
            rows=[json.loads(l) for l in (Path(d)/'http.jsonl').read_text().splitlines()]
            attempts=[json.loads(l) for l in (Path(d)/'attempts.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows),1);self.assertEqual(len(attempts),1)
            self.assertEqual(rows[0]['request_id'],attempts[0]['request_id'])
            self.assertIn('ended_at',rows[0]);self.assertGreaterEqual(rows[0]['ms'],0)
            self.assertNotIn('headers',rows[0]);return rows,request_counts(rows,attempts)
    def test_timeout_durable_even_when_reraised(self):
        def fail(r):raise httpx.ReadTimeout('sensitive text must not be logged')
        rows,c=self.collect(fail,False)
        self.assertIsNone(rows[0]['status_code']);self.assertEqual(c['timeouts'],1)
        self.assertNotIn('sensitive',json.dumps(rows));self.assertEqual(c['successful_response_samples'],0)
    def test_connect_failure(self):
        def fail(r):raise httpx.ConnectError('private')
        rows,c=self.collect(fail);self.assertEqual(c['transport_exceptions'],1);self.assertEqual(c['timeouts'],0)
    def test_http_error_is_response(self):
        rows,c=self.collect(lambda r:httpx.Response(503,json={'catalog_version':'v1','request_id':'server'}))
        self.assertEqual(c['http_errors'],1);self.assertEqual(c['responses_received'],1)
    def test_invalid_json_is_not_success(self):
        rows,c=self.collect(lambda r:httpx.Response(200,text='not json'))
        self.assertEqual(c['response_parse_errors'],1);self.assertEqual(c['successful_response_samples'],0)
        self.assertEqual(rows[0]['status_code'],200)
    def test_non_object_json_is_not_success(self):
        _,c=self.collect(lambda r:httpx.Response(200,json=[]));self.assertEqual(c['response_parse_errors'],1)
    def test_version_mismatch_persisted(self):
        _,c=self.collect(lambda r:httpx.Response(200,json={'catalog_version':'v2'}));self.assertEqual(c['contract_errors'],1)
    def test_internal_fallback_http200_is_separate(self):
        _,c=self.collect(lambda r:httpx.Response(200,json={'catalog_version':'v1','trace':[{'stage':'fallback','source':'fallback','note':'timeout'}]}))
        self.assertEqual(c['successful_response_samples'],1);self.assertEqual(c['http_errors'],0)
        self.assertEqual(c['successful_http_with_dependency_fallback'],1);self.assertEqual(c['successful_http_with_explicit_timeout'],1)
    def test_unfinished_attempt_not_dropped(self):
        c=request_counts([], [{'request_id':'a'}]);self.assertEqual(c['attempts'],1)
        self.assertEqual(c['incomplete_requests'],1);self.assertEqual(c['responses_received'],0)
    def test_recovered_internal_retry_is_not_http_failure(self):
        c=request_counts([{'status':200,'body':{'trace':[{'stage':'rec','retry_history':[{'status':'failed'}]}]}}])
        self.assertEqual(c['http_errors'],0);self.assertEqual(c['successful_http_with_failed_internal_attempts'],1)
        self.assertEqual(c['successful_http_with_explicit_timeout'],0)
    def test_ai_off_fallback_not_dependency_timeout(self):
        c=request_counts([{'request_id':'a','status':200,'body':{'trace':[{'stage':'Q4','source':'fallback','note':'ai_disabled'}]}}])
        self.assertEqual(c['successful_http_with_fallback'],1)
        self.assertEqual(c['successful_http_with_dependency_fallback'],0)
        self.assertIsNone(c['incomplete_requests'])
    def test_interruption_retains_started_request(self):
        with tempfile.TemporaryDirectory() as d:
            c=Collector(d,'v1','http://test','http://test','http://test','redis://127.0.0.1:1','test:')
            def interrupt(r):raise KeyboardInterrupt()
            c.client.close();c.client=httpx.Client(transport=httpx.MockTransport(interrupt))
            with self.assertRaises(KeyboardInterrupt):c.call('gateway','/api/search')
            c.close()
            starts=[json.loads(l) for l in (Path(d)/'attempts.jsonl').read_text().splitlines()]
            self.assertEqual((Path(d)/'http.jsonl').read_text(),'')
            self.assertEqual(request_counts([],starts)['incomplete_requests'],1)
    def test_benchmark_continues_and_counts_failed_sample(self):
        from evaluation.benchmark import measure
        with tempfile.TemporaryDirectory() as d:
            class Fake:
                folder=Path(d);n=0
                def call(self,*args,**kwargs):
                    self.n+=1;failed=self.n==6
                    return {'ms':10.,'status':None if failed else 200,'status_code':None if failed else 200,
                        'request_id':str(self.n),'response_request_id':None if failed else 'response',
                        'started_at':'start','ended_at':'end','error_kind':'timeout' if failed else None,
                        'error_type':'ReadTimeout' if failed else None,'body':{} if failed else {'results':[],'trace':[]}}
            c=Fake();result=measure(c,{},samples=3,conditions=('personalized_search',))['conditions']['personalized_search']
            self.assertEqual(c.n,8);self.assertEqual(result['accounting']['attempts'],3)
            self.assertEqual(result['accounting']['timeouts'],1);self.assertEqual(result['successful_responses'],2)
            self.assertTrue(result['measurement_complete']);self.assertEqual(result['status'],'fail')
if __name__=='__main__':unittest.main()
