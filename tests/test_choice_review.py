"""Tests for the offline review harness, not claims about human usability."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / 'tmp/v1-choice-review-20261125/outfits.json'


@unittest.skipUnless(RESULT.exists(), 'Finite local review artifacts are not in Git')
class ReviewEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(RESULT.read_text(encoding='utf-8'))

    def test_inputs_and_pools_matched(self):
        self.assertEqual(len(self.data['candidates']), 50)
        self.assertEqual(len({r['item_id'] for r in self.data['candidates']}), 50)
        for c in self.data['cases'].values():
            self.assertEqual(c['value']['pool_ids'], c['quality']['pool_ids'])
            self.assertTrue(c['matched_pools'])

    def test_totals_and_anchor_and_swap(self):
        count = 0
        for c in self.data['cases'].values():
            for taste in ('value', 'quality'):
                for rows, swap in zip(c[taste]['board']['sets'], c[taste]['swaps']):
                    count += 1
                    total = sum(r['price'] for r in rows)
                    self.assertEqual(total, rows[0]['set_total_price'])
                    self.assertLessEqual(total, c['params']['budget'])
                    if 'anchor_item_id' in c['params']:
                        self.assertEqual([r['item_id'] for r in rows if r['locked']], [c['params']['anchor_item_id']])
                    kept = sum(r['price'] for r in rows if r['slot'] != 'top')
                    for r in swap['alternatives']:
                        self.assertEqual(kept + r['price'], r['set_total_price'])
        self.assertEqual(count, 12)

    def test_no_invented_human_or_supplier_success(self):
        self.assertEqual(self.data['provider_calls'], 0)
        self.assertEqual(self.data['human_evaluators'], 0)
        self.assertIn('Offline', self.data['scope'])


class PreviewSafety(unittest.TestCase):
    def test_only_loopback_and_static_outputs(self):
        spec = importlib.util.spec_from_file_location('choice_server', ROOT / 'tools/serve_choice_preview.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        handler = object.__new__(module.Handler)
        for path in ('/../.env', '/%2e%2e/.env', '/.git/config', '/api/search', '/blind-key.json'):
            handler.path = path
            self.assertFalse(handler.safe_path(), path)


if __name__ == '__main__':
    unittest.main()
