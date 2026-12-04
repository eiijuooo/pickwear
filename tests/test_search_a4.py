"""A4 contract, real Q6 effect and three-branch search; provider is a test double."""
import base64
import io
import json
import time
import unittest
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from PIL import Image
from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import AIPolicy, request_policy, search_policy
from common.catalog import Catalog
from search_engine.engine import SearchEngine
from search_engine.intent import interpret, merge_ai, request_contract
from search_engine.query_parser import parse_details
from tests.test_ai_gateway import CONFIG, Ledger

QUERY = '남성 바지 10만원 이하로 찾고 있어요. 몸에 달라붙지 않고 넉넉했으면 좋겠어요.'


class A4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(Path(__file__).resolve().parents[1] / 'data')
        out = io.BytesIO(); Image.new('RGB', (240, 240)).save(out, 'PNG')
        cls.photo = base64.b64encode(out.getvalue()).decode()

    def setUp(self):
        forbidden = patch('socket.getaddrinfo', side_effect=AssertionError('network forbidden'))
        forbidden.start(); self.addCleanup(forbidden.stop)

    def test_small_contract_and_rule_protection(self):
        parsed, _ = parse_details(QUERY)
        prompt, schema = request_contract(parsed)
        old = Path('common/prompts/search_parse.schema.json').read_text(encoding='utf8')
        self.assertLess(len(json.dumps(schema, ensure_ascii=False)), len(old))
        result = merge_ai(parsed, {'conditions': [
            {'field': 'fit', 'value': 'over'}, {'field': 'gender', 'value': 'women'},
            {'field': 'price_max', 'value': 999999}, {'field': 'colors', 'value': 'winter'}]})
        self.assertEqual(result['price_max'], 100000)
        self.assertEqual(result['gender'], 'men')
        self.assertEqual(result['fit'], 'over')
        self.assertEqual(result['colors'], [])
        self.assertNotIn('price_max', schema['properties']['conditions']['items']['properties']['field']['enum'])

    def test_partial_interpretation_keeps_unrepresented_expression(self):
        parsed, _ = parse_details(QUERY + ' 사진보다 기장이 짧으면 좋겠어요.')
        class AI:
            def complete_json(self, *_):
                return {'conditions': [{'field':'fit','value':'over'}],
                        'unresolved': ['사진보다 기장이 짧으면 좋겠어요.']}
        result, meta = interpret(parsed, AI())
        self.assertEqual(result['fit'], 'over')
        self.assertEqual(meta['unresolved'], ['사진보다 기장이 짧으면 좋겠어요.'])

    def test_relative_photo_width_cannot_be_claimed_as_absolute_slim_fit(self):
        parsed, _ = parse_details('사진 속 바지보다 통이 좁았으면 좋겠어요')
        _, schema = request_contract(parsed)
        self.assertNotIn('fit', schema['properties']['conditions']['items']['properties']['field']['enum'])
        self.assertIsNone(merge_ai(parsed, {'conditions':[{'field':'fit','value':'slim'}]})['fit'])
        class AI:
            def complete_json(self, *_): return {'conditions':[], 'unresolved':[]}
        result, meta = interpret(parsed, AI())
        self.assertTrue(meta['unsupported_comparisons'])
        self.assertTrue(any('통이 좁' in v for v in meta['unresolved']))

    def test_three_cold_branches_start_together_then_cache(self):
        barrier = Barrier(3); calls = []; ledger = Ledger()
        def provider(kind, *_):
            calls.append((kind, time.monotonic())); barrier.wait(timeout=1)
            return {'conditions':[{'field':'fit','value':'over'}], 'unresolved':[]} if kind == 'generate' else self.catalog.matrix[0].tolist()
        ai = Gateway(ledger, CONFIG, provider)
        engine = SearchEngine(self.catalog, ai=ai, ai_disabled=False)
        payload = {'query': QUERY, 'image_base64': self.photo, 'top_k': 12}
        with request_policy(search_policy('three-cold')):
            result = engine.search(payload)
        self.assertEqual({x[0] for x in calls}, {'embed_text','embed_image','generate'})
        self.assertLess(max(x[1] for x in calls)-min(x[1] for x in calls), .2)
        self.assertEqual(result['ai']['provider_calls'], 3)
        q4 = next(x for x in result['trace'] if x['stage']=='Q4')
        self.assertEqual(q4['vector_inputs'], ['text','image'])
        q6 = next(x for x in result['trace'] if x['stage']=='Q6')
        self.assertEqual(q6['conditions']['ai_applied']['ranking']['fit'], 'over')
        self.assertTrue(all(x['price'] <= 100000 for x in result['results']))
        with request_policy(search_policy('three-cache')):
            cached = engine.search(payload)
        self.assertEqual(cached['ai']['provider_calls'], 0)
        self.assertEqual({x['status'] for x in cached['ai']['records']}, {'cache'})
        self.assertEqual([(x['item_id'],x['score']) for x in result['results']],
                         [(x['item_id'],x['score']) for x in cached['results']])

    def test_timeout_keeps_successful_vectors_and_rule_price(self):
        def provider(kind, *_):
            if kind == 'generate': time.sleep(.15)
            return {'conditions':[], 'unresolved':[]} if kind == 'generate' else self.catalog.matrix[0].tolist()
        ai = Gateway(Ledger(), CONFIG, provider)
        with request_policy(AIPolicy('short-a4',frozenset(('A3','A4')),time.time()+.08,3)):
            result = SearchEngine(self.catalog,ai=ai,ai_disabled=False).search(
                {'query':QUERY,'image_base64':self.photo})
        self.assertNotEqual(result['search_mode'], 'keyword')
        self.assertEqual(result['parsed_query']['price_max'], 100000)
        q3 = next(x for x in result['trace'] if x['stage']=='Q3')
        self.assertEqual(q3['status'], 'fallback')
        self.assertTrue(q3['unresolved'])
        time.sleep(.15)

    def test_limit_before_provider_is_skipped_not_timeout(self):
        ai = Gateway(Ledger(), {**CONFIG,'AI_DAILY_LIMIT':'0'}, lambda *_: self.fail('no call'))
        with request_policy(search_policy('zero')):
            result = SearchEngine(self.catalog,ai=ai,ai_disabled=False).search({'query':QUERY})
        a4 = next(x for x in result['ai']['records'] if x['point']=='A4')
        self.assertEqual((a4['status'],a4['provider_calls'],a4['reason']),('skipped',0,'ai_call_limit'))
        self.assertEqual(result['parsed_query']['price_max'], 100000)
        self.assertTrue(all(x['price'] <= 100000 for x in result['results']))


if __name__ == '__main__': unittest.main()
