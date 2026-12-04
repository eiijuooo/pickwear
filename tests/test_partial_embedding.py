import unittest
from types import SimpleNamespace
import numpy as np
from common.ai_gateway import AIUnavailable
from search_engine.embedding_inputs import collect


class PartialEmbeddingTests(unittest.TestCase):
    def run_case(self, failures=()):
        calls = []
        def get(kind):
            calls.append(kind)
            if kind in failures:
                raise AIUnavailable('ai_call_limit')
            v = np.zeros(768, dtype=np.float32)
            v[0 if kind == 'image' else 1] = 1
            return v.tolist()
        ai = SimpleNamespace(embed_text=lambda _: get('text'), embed_image=lambda _: get('image'))
        return collect(ai, '검정 바지 6만원 이하', b'image', None, False, True), calls

    def test_successful_photo_survives_text_failure(self):
        (vector, reason, used, failures), calls = self.run_case(('text',))
        self.assertEqual(used, ['image'])
        self.assertEqual(failures, {'text': 'ai_call_limit'})
        self.assertEqual(calls, ['text', 'image'])
        self.assertIsNone(reason)
        self.assertEqual(vector[0], 1)

    def test_successful_text_survives_photo_failure(self):
        (vector, _, used, failures), _ = self.run_case(('image',))
        self.assertEqual(used, ['text'])
        self.assertEqual(failures, {'image': 'ai_call_limit'})
        self.assertEqual(vector[1], 1)

    def test_both_fail_and_both_succeed_are_distinct(self):
        (vector, reason, used, failures), _ = self.run_case(('image', 'text'))
        self.assertIsNone(vector)
        self.assertEqual(reason, 'ai_call_limit')
        self.assertEqual(used, [])
        self.assertEqual(len(failures), 2)
        (vector, reason, used, failures), _ = self.run_case()
        self.assertEqual(used, ['text', 'image'])
        self.assertEqual(failures, {})
        self.assertAlmostEqual(float(vector[0]), float(vector[1]))

    def test_off_never_attempts_supplier(self):
        ai = SimpleNamespace(embed_text=lambda _: self.fail('provider forbidden'))
        self.assertEqual(collect(ai, 'query', None, None, True, True)[1], 'ai_disabled')

    def test_invalid_combination_uses_explicit_fallback(self):
        v = np.zeros(768, dtype=np.float32); v[0] = 1
        ai = SimpleNamespace(embed_text=lambda _: v.tolist(), embed_image=lambda _: (-v).tolist())
        vector, reason, used, failed = collect(ai, 'query', b'image', None, False, True)
        self.assertIsNone(vector); self.assertEqual(used, [])
        self.assertEqual(reason, 'embedding_unavailable'); self.assertIn('fusion', failed)
