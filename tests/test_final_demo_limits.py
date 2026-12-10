import concurrent.futures
from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4
from PIL import Image
from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import AIPolicy, request_policy
from common.ai_limits import reserve, photo_settings, LimitConfigurationError
from common import ai_identity
from tests.ai_limit_store import CounterStore

NOW = datetime(2026, 12, 10, 23, 59, 59, tzinfo=timezone.utc)
CONFIG = {'AI_DISABLED':'0','LLM_PROVIDER':'gemini','LLM_API_KEY':'isolated-test-token',
          'QUERY_EMBEDDING_MODEL':'gemini-embedding-2','EMBEDDING_DIM':'768',
          'GENERATION_MODEL':'gemini-3.1-flash-lite','AI_DAILY_LIMIT':'15000',
          'AI_RUN_ID':'isolated-do-not-reset','AI_RUN_EMBEDDING_LIMIT':'12000',
          'AI_RUN_GENERATION_LIMIT':'6000'}


class Limits(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/'counters.sqlite'
        self.state = CounterStore(self.path)
        self.member = str(uuid4())
        self.calls = []
        self.gateway = Gateway(self.state, CONFIG.copy(), self.provider)
        self.no_sdk = patch('common.ai_gateway.sdk_modules', side_effect=AssertionError('real provider forbidden'))
        self.no_sdk.start()

    def tearDown(self):
        self.no_sdk.stop()
        self.temp.cleanup()

    def provider(self, *args):
        self.calls.append(args[0])
        return [1.0]*768

    def policy(self, member=None):
        return AIPolicy(str(uuid4()), frozenset(['A3','A4']), time.time()+5, 3, member_id=member or self.member)

    def reserve(self, config=None, member=None, when=NOW):
        record={}
        with patch('common.ai_limits.now', return_value=when):
            keys=reserve(self.state,self.policy(member),config or CONFIG,'A3','embed_image',record)
        return keys,record

    def test_100_distinct_photo_misses_and_cache_hits(self):
        images=[]
        for index in range(100):
            stream=io.BytesIO()
            Image.new('RGB',(32,32),(index*2,0,100)).save(stream,'PNG')
            images.append(stream.getvalue())
            with request_policy(self.policy()) as policy:
                self.gateway.embed_image(images[-1])
        self.assertEqual(len(self.calls),100)
        for image in images:
            with request_policy(self.policy()):
                self.gateway.embed_image(image)
        self.assertEqual(len(self.calls),100)
        self.assertEqual(self.state.get('metrics:ai_result:A3:embed_image_attempt'),200)
        self.assertEqual(self.state.get('metrics:ai_result:A3:embed_image_provider'),100)
        self.assertEqual(self.state.get('metrics:ai_result:A3:cache'),100)
        self.assertEqual(self.state.get('metrics:ai_result:A3:embed_image_cache'),100)
        self.assertEqual(self.state.get('ai:run:isolated-do-not-reset:embedding'),100)

    def test_member_service_boundaries_demo_and_expiry(self):
        config={**CONFIG,'AI_PHOTO_MEMBER_DAILY_LIMIT':'2','AI_PHOTO_SERVICE_DAILY_LIMIT':'4'}
        self.assertIsNotNone(self.reserve(config)[0])
        self.assertIsNotNone(self.reserve(config)[0])
        self.assertEqual(self.reserve(config)[1]['limit_scope'],'photo_member_daily')
        second=str(uuid4())
        self.assertIsNotNone(self.reserve(config,second)[0])
        demo={**config,'AI_PHOTO_DEMO_MEMBER_IDS':self.member,'AI_PHOTO_DEMO_UNTIL':(NOW+timedelta(hours=2)).isoformat()}
        self.assertIsNotNone(self.reserve(demo)[0])
        self.assertEqual(self.reserve(demo)[1]['limit_scope'],'photo_service_daily')
        self.assertNotIn(self.member,photo_settings(demo,NOW+timedelta(hours=3))[2])
        subject=hashlib.sha256(self.member.encode()).hexdigest()
        self.assertEqual(self.state.get(f'ai:photo:daily:20261210:member:{subject}'),3)

    def test_multiple_blocks_daily_rollover_and_persistent_run(self):
        config={**CONFIG,'AI_DAILY_LIMIT':'1','AI_RUN_EMBEDDING_LIMIT':'1','AI_PHOTO_MEMBER_DAILY_LIMIT':'1'}
        self.reserve(config)
        blocked=self.reserve(config)[1]
        self.assertEqual(blocked['limit_scope'],'multiple')
        self.assertIsNone(blocked['reset_at'])
        self.assertEqual({b['scope'] for b in blocked['limit_blockers']},{'service_daily','run_embedding','photo_member_daily'})
        self.state=CounterStore(self.path)
        tomorrow=self.reserve(config,when=NOW+timedelta(seconds=2))[1]
        self.assertEqual(tomorrow['limit_scope'],'run_embedding')
        self.assertIsNone(tomorrow['reset_at'])
        raised={**config,'AI_RUN_EMBEDDING_LIMIT':'2'}
        self.assertIsNotNone(self.reserve(raised,when=NOW+timedelta(seconds=2))[0])
        self.assertEqual(self.state.get('ai:run:isolated-do-not-reset:embedding'),2)

    def test_concurrent_reservations_do_not_exceed_service_cap(self):
        config={**CONFIG,'AI_PHOTO_SERVICE_DAILY_LIMIT':'7'}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _: self.reserve(config),range(24)))
        self.assertEqual(sum(keys is not None for keys,_ in results),7)
        self.assertEqual(self.state.get('ai:photo:daily:20261210:service'),7)

    def test_bad_configs_fail_closed_and_no_counter_mutation(self):
        for key in ('AI_PHOTO_MEMBER_DAILY_LIMIT','AI_PHOTO_SERVICE_DAILY_LIMIT','AI_DAILY_LIMIT','AI_RUN_EMBEDDING_LIMIT'):
            for value in ('','oops','-1','1.1'):
                with self.assertRaises(LimitConfigurationError):
                    self.reserve({**CONFIG,key:value})
        for values in ({'AI_PHOTO_DEMO_MEMBER_IDS':'display-name'},
                       {'AI_PHOTO_DEMO_MEMBER_IDS':self.member},
                       {'AI_PHOTO_DEMO_UNTIL':'tomorrow'}):
            with self.assertRaises(LimitConfigurationError):
                self.reserve({**CONFIG,**values})
        self.assertIsNone(self.state.get('ai:run:isolated-do-not-reset:embedding'))

    def test_failure_timeout_and_redis_unavailable(self):
        class QuotaError(RuntimeError):
            code=429
        def failing(*args):
            self.calls.append(args[0])
            raise QuotaError('RESOURCE_EXHAUSTED')
        self.gateway.provider=failing
        with request_policy(self.policy()) as p:
            with self.assertRaises(AIUnavailable):self.gateway.embed_text('limited')
        self.assertEqual(p.records[-1]['failure_category'],'quota')
        self.assertEqual(self.state.get('ai:run:isolated-do-not-reset:embedding'),1)
        self.gateway.provider=lambda *a: time.sleep(.08) or [1.0]*768
        policy=self.policy();policy.deadline=time.time()+.03;policy.reserve_seconds=0
        with request_policy(policy):
            with self.assertRaises(AIUnavailable):self.gateway.embed_text('timeout')
        time.sleep(.1)
        self.assertEqual(self.state.get('ai:run:isolated-do-not-reset:embedding'),2)
        self.state.down=True
        with request_policy(self.policy()):
            with self.assertRaisesRegex(AIUnavailable,'redis_limit_unavailable'):self.gateway.embed_text('redis down')

    def test_signed_private_member_does_not_trust_body_or_unsigned_header(self):
        rid=str(uuid4());deadline=str(time.time()+4)
        with patch.object(ai_identity,'signing_key',return_value='test-only-hop'):
            headers={'X-Request-ID':rid,'X-Deadline-Unix':deadline,
                     **ai_identity.headers(self.member,rid,deadline)}
            self.assertEqual(ai_identity.verified(headers),self.member)
            self.assertIsNone(ai_identity.verified({**headers,'X-AI-Member':str(uuid4())}))
            self.assertIsNone(ai_identity.verified({**headers,'X-Request-ID':'other'}))
            self.assertIsNone(ai_identity.verified({'X-AI-Member':self.member,'user_id':self.member}))

    def test_missing_private_key_denies_ai_without_breaking_rule_requests(self):
        with patch('common.ai_gateway.configuration',return_value={}):
            self.assertEqual(ai_identity.headers(self.member,'request','deadline'),{'X-AI-Allow':'0'})
            self.assertEqual(ai_identity.headers(None,'request','deadline'),{})
        with patch('common.ai_gateway.configuration',return_value={'AI_MEMBER_HOP_SECRET':'short'}):
            self.assertEqual(ai_identity.signing_key(),'')
        secret='isolated-test-hop-secret-at-least-thirty-two'
        with patch('common.ai_gateway.configuration',return_value={'AI_MEMBER_HOP_SECRET':secret}):
            self.assertEqual(ai_identity.signing_key(),secret)


if __name__=='__main__':unittest.main()
