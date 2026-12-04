"""Network forbidden; real search orchestration and supplier boundary test doubles."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
import socket
import time
import unittest
from unittest.mock import patch
from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import AIPolicy, request_policy
from common.catalog import Catalog
from search_engine.engine import SearchEngine
from tests.test_ai_gateway import CONFIG, Ledger


class ParallelSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=Catalog(Path(__file__).resolve().parents[1]/'data')

    def setUp(self):
        self.dns=patch('socket.getaddrinfo',side_effect=AssertionError('network forbidden'))
        self.dns.start();self.addCleanup(self.dns.stop)

    def run_case(self,fail=None,deadline=1.0,delay=.03,shared=None):
        ledger=shared or Ledger();barrier=Barrier(2);calls=[]
        def provider(kind,*args):
            calls.append((kind,time.monotonic()))
            barrier.wait(timeout=.5)
            time.sleep(delay)
            if kind==fail:raise AIUnavailable('injected')
            return self.catalog.matrix[0].tolist() if kind=='embed_text' else {'conditions':[{'field':'fit','value':'regular'}],'unresolved':[]}
        gateway=Gateway(ledger,CONFIG,provider)
        policy=AIPolicy('parallel-'+str(time.time_ns()),frozenset(('A3','A4')),time.time()+deadline,2)
        with request_policy(policy):
            result=SearchEngine(self.catalog,ai=gateway,ai_disabled=False).search({'query':'검정 셔츠 차분하고 정돈된 분위기','top_k':3})
        return result,policy,calls,ledger

    def test_simultaneous_success_preserves_rules_and_accounting(self):
        result,policy,calls,ledger=self.run_case()
        self.assertEqual(len(calls),2)
        self.assertLess(abs(calls[0][1]-calls[1][1]),.15)
        self.assertEqual(result['parsed_query']['colors'],['black'])
        self.assertEqual(result['parsed_query']['fit'],'regular')
        self.assertEqual({r['point']:r['status'] for r in result['ai']['records']},{'A3':'ok','A4':'ok'})
        self.assertEqual(result['ai']['provider_calls'],ledger.values['ai:request:'+policy.request_id+':calls'])
        self.assertTrue(all('started_at' in r and 'finished_at' in r for r in policy.records))
        self.assertEqual([r['stage'] for r in result['trace']],['Q1','Q2','Q4','Q3','Q5','Q6','Q7'])

    def test_a4_failure_keeps_vector_and_rules(self):
        result,_,_,_=self.run_case('generate')
        self.assertEqual(result['search_mode'],'hybrid')
        self.assertIn('ai_interpretation',result['degraded'])
        self.assertEqual(result['parsed_query']['colors'],['black'])

    def test_a3_failure_keeps_valid_a4_and_keyword_result(self):
        result,_,_,_=self.run_case('embed_text')
        self.assertEqual(result['search_mode'],'keyword')
        self.assertEqual(result['parsed_query']['fit'],'regular')
        self.assertIn('ai_embedding',result['degraded'])

    def test_expired_deadline_no_late_cache_or_extra_attempt(self):
        result,policy,calls,ledger=self.run_case(deadline=.05,delay=.12)
        time.sleep(.15)
        self.assertEqual(len(calls),2)
        self.assertEqual(result['ai']['provider_calls'],2)
        self.assertFalse(any(k.startswith('cache:') for k in ledger.values))
        self.assertTrue(all(r['status']=='fail' for r in policy.records))

    def test_cached_pair_needs_no_provider(self):
        _,_,_,ledger=self.run_case()
        result,_,calls,_=self.run_case(shared=ledger)
        self.assertEqual(calls,[])
        self.assertEqual(result['ai']['provider_calls'],0)
        self.assertEqual({r['status'] for r in result['ai']['records']},{'cache'})

    def test_atomic_cap_with_parallel_boundary(self):
        ledger=Ledger();gateway=Gateway(ledger,CONFIG,lambda *a:[1.0]*768)
        policy=AIPolicy('one',frozenset(('A3',)),time.time()+1,1)
        def attempt(text):
            with request_policy(policy):
                try:gateway.embed_text(text)
                except AIUnavailable:pass
        with ThreadPoolExecutor(2) as pool:list(pool.map(attempt,['a','b']))
        self.assertEqual(sum(r['provider_calls'] for r in policy.records),1)
        self.assertEqual(ledger.values['ai:request:one:calls'],1)

    def test_queued_work_after_deadline_does_not_reserve_or_dispatch(self):
        blocked=Event();calls=[];ledger=Ledger()
        with ThreadPoolExecutor(1) as pool:
            holding=pool.submit(blocked.wait)
            with patch('common.ai_gateway.EXECUTOR',pool):
                gateway=Gateway(ledger,CONFIG,lambda *a:calls.append(1) or [1.0]*768)
                policy=AIPolicy('queued',frozenset(('A3',)),time.time()+.03,1)
                with request_policy(policy),self.assertRaises(AIUnavailable):gateway.embed_text('x')
                policy.cancelled.set();blocked.set();holding.result()
        self.assertEqual(calls,[])
        self.assertNotIn('ai:request:queued:calls',ledger.values)
        self.assertEqual(policy.records[0]['provider_calls'],0)

    def test_cancelled_interpretation_releases_capacity(self):
        from threading import BoundedSemaphore
        from search_engine import parallel_ai
        blocked=Event();slots=BoundedSemaphore(1)
        with ThreadPoolExecutor(1) as pool:
            holding=pool.submit(blocked.wait)
            with patch.object(parallel_ai,'POOL',pool),patch.object(parallel_ai,'SLOTS',slots):
                policy=AIPolicy('cancel',frozenset(('A4',)),time.time()+1,2)
                future=parallel_ai.start(policy,lambda:None)
                self.assertTrue(future.cancel())
                self.assertTrue(slots.acquire(blocking=False))
                slots.release();blocked.set();holding.result()
