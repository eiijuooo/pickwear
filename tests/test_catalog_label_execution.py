import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from common.style_artifact import digest
from common.style_policy import policy
from tools.catalog_final.checkpoint import Ledger, StopRun, RateLimiter
from tools.catalog_final.label_run import approved


class LabelExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.plan={'limits':{'max_count_token_requests':4,'max_generation_attempts':4,'max_usd':.02},
            'history':{'attempts':29},'queue_sha256':'queue','policy_sha256':digest(policy())}
        self.ledger=Ledger(Path(self.tmp.name)/'trial.sqlite3',self.plan,digest(self.plan))
        self.jobs=[{'item_id':str(n),'job_sha256':str(n)} for n in range(4)]
        self.ledger.initialize(self.jobs)

    def prepare(self,key):
        self.assertTrue(self.ledger.claim(key));self.ledger.reserve_count(key)

    def test_approval_binding_and_no_implicit_old_allowance(self):
        with self.assertRaises(StopRun):approved(self.plan,{'approved':True},'queue')
        value={'approved':True,'approval_reference':'explicit user decision','plan_sha256':digest(self.plan),'limits':self.plan['limits']}
        approved(self.plan,value,'queue')
        with self.assertRaises(StopRun):approved(self.plan,value,'different-queue')

    def test_duplicate_and_restart_do_not_call_success_again(self):
        self.prepare('0');self.ledger.reserve_generation('0',.01)
        self.ledger.finish_generation('0','classified_neutral_basic',.001)
        restarted=Ledger(self.ledger.path,self.plan,digest(self.plan));restarted.initialize(self.jobs)
        self.assertFalse(restarted.claim('0'))
        with self.assertRaises(StopRun):restarted.reserve_generation('0',.01)
        self.assertEqual(restarted.stats()['generation_attempts'],1)

    def test_unknown_usage_keeps_reservation(self):
        self.prepare('0');self.ledger.reserve_generation('0',.015)
        self.ledger.finish_generation('0','transport_unknown',None)
        self.prepare('1')
        with self.assertRaisesRegex(StopRun,'cost_cap'):self.ledger.reserve_generation('1',.006)
        self.assertEqual(self.ledger.stats()['unknown_or_inflight_reserved_usd'],.015)

    def test_receipt_releases_unused_reservation_not_attempt_count(self):
        self.prepare('0');self.ledger.reserve_generation('0',.015)
        self.ledger.finish_generation('0','classified_style_evidence',.001)
        self.prepare('1');self.ledger.reserve_generation('1',.015)
        self.assertEqual(self.ledger.stats()['generation_attempts'],2)
        self.assertAlmostEqual(self.ledger.stats()['cost_guard_usd'],.016)

    def test_atomic_parallel_reservation_cannot_overspend(self):
        for key in ('0','1','2','3'):self.prepare(key)
        def reserve(key):
            try:self.ledger.reserve_generation(key,.009);return True
            except StopRun:return False
        with ThreadPoolExecutor(max_workers=4) as pool:values=list(pool.map(reserve,('0','1','2','3')))
        self.assertEqual(sum(values),2);self.assertLessEqual(self.ledger.stats()['cost_guard_usd'],.02)

    def test_changed_plan_cannot_reset_ledger(self):
        with self.assertRaisesRegex(StopRun,'plan_changed'):Ledger(self.ledger.path,self.plan,'new')

    def test_stop_after_count_resumes_without_second_count(self):
        self.prepare('0');self.ledger.counted('0',2100)
        restarted=Ledger(self.ledger.path,self.plan,digest(self.plan));restarted.initialize(self.jobs)
        self.assertTrue(restarted.claim('0'));self.assertEqual(restarted.prior_count('0'),2100)
        restarted.reserve_generation('0',.01)
        self.assertEqual(restarted.stats()['count_requests'],1)

    def test_limiter_and_stop_do_not_wait_forever(self):
        stop=threading.Event();limiter=RateLimiter(1,100)
        self.assertTrue(limiter.wait(50,stop));stop.set();self.assertFalse(limiter.wait(50,stop))
        with self.assertRaises(StopRun):limiter.wait(101,threading.Event())

    def test_existing_stop_file_prevents_any_provider_request(self):
        from tools.catalog_final import label_run
        folder=Path(self.tmp.name)/'full-labeling';folder.mkdir();(folder/'STOP').touch()
        with patch.object(label_run,'OUT',Path(self.tmp.name)),patch.object(label_run,'metadata') as metadata:
            with self.assertRaisesRegex(StopRun,'stop_file_present'):label_run.run_locked(self.plan,self.jobs)
            metadata.assert_not_called()
        self.assertEqual(self.ledger.stats()['generation_attempts'],0)

    def test_rate_limit_preserves_failure_and_slows_only_future_jobs(self):
        from tools.catalog_final.execution_control import PaidRateLimiter
        destination=Path(self.tmp.name)/'rate.json';stop=threading.Event()
        limiter=PaidRateLimiter(120,400000,destination)
        limiter.rate_limited({'retry-after':'90'},'{}',stop)
        self.assertFalse(stop.is_set());self.assertEqual(limiter.rpm,60)
        stored=json.loads(destination.read_text(encoding='utf8'))
        self.assertEqual(stored['rate_events'][0]['wait_seconds'],90)
        self.assertFalse(stored['rate_events'][0]['failed_job_retry'])
        limiter.rate_limited({},'{}',stop);self.assertTrue(stop.is_set())
        with self.assertRaisesRegex(StopRun,'provider_limit_not_reset'):PaidRateLimiter(120,400000,destination)

    def test_daily_limit_stops_and_pilot_gate_is_not_human_approval(self):
        from tools.catalog_final.execution_control import PaidRateLimiter,gate_full_run
        folder=Path(self.tmp.name);stop=threading.Event()
        limiter=PaidRateLimiter(120,400000,folder/'rate.json')
        limiter.rate_limited({},'{"message":"quota per day exceeded"}',stop)
        self.assertTrue(stop.is_set())
        with self.assertRaisesRegex(StopRun,'first_50_review_required'):gate_full_run(folder,'plan','queue')
        (folder/'pilot-review.json').write_text(json.dumps({'continue_within_existing_approval':True,
            'plan_sha256':'plan','queue_sha256':'queue','reviewer_kind':'agent_not_human'}),encoding='utf8')
        gate_full_run(folder,'plan','queue')

    def test_provider_raw_persisted_and_neutral_not_forced(self):
        from tools.catalog_final.common import ai_gateway as gateway
        from tools.style_integration.observation import features,validate
        values={k:'unobservable' for k in features()}
        class Response:
            status_code=200
            def __init__(self,body):self.body=body;self.text=json.dumps(body)
            def json(self):return self.body
        class Client:
            headers={'x-goog-api-key':'unit-test-no-real-key'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def post(self,url,json):
                if url.endswith(':countTokens'):return Response({'totalTokens':2100})
                return Response({'usageMetadata':{'promptTokenCount':2100,'candidatesTokenCount':350},
                    'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':__import__('json').dumps(values)}]}}]})
        job={'job_sha256':'0','item_id':'0','category_l1':'top','binding':{'item_id':'0'}}
        self.assertTrue(self.ledger.claim('0'))
        with patch.object(gateway,'client',return_value=Client()),patch.object(gateway,'OUT',Path(self.tmp.name)):
            result=gateway.generate(job,b'fixture-bytes','image/png',self.ledger,RateLimiter(10,10000),threading.Event())
        stored=Path(self.tmp.name)/'full-labeling/receipts/0.json'
        self.assertIn('response_body',json.loads(stored.read_text(encoding='utf8')))
        self.assertEqual(result['status'],'ok')
        self.assertEqual(validate(result['value'],job['binding'],job['binding'])['publication'],'hold')
        self.assertEqual(self.ledger.stats()['generation_attempts'],1)


if __name__=='__main__':unittest.main()
