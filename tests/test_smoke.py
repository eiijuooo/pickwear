"""Independent smoke expectations and transport failure ledger."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from tools.smoke_test import Audit, counters, check_meta, validate_sets
from common.operator_start import prepare
from dotenv import dotenv_values


class SmokeTests(unittest.TestCase):
    def test_role_projection_roundtrip_and_no_ai_key(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'role.env'
            env={'ADMIN_TOKEN':'test$literal"#\\end','LLM_API_KEY':'test-not-a-real-key'}
            prepare(env,target)
            self.assertNotIn('ADMIN_TOKEN',env)
            self.assertEqual(dotenv_values(target,interpolate=False),{'ADMIN_TOKEN':'test$literal"#\\end'})
            self.assertEqual(env['SETTINGS_FILE'],str(target))
            self.assertNotIn('LLM_API_KEY',target.read_text())

    def test_missing_role_token_fails_closed(self):
        with self.assertRaises(RuntimeError):prepare({'ADMIN_TOKEN':' '})

    def test_counter_failure_is_not_zero(self):
        for body in ({}, {'ai_calls': None}, {'ai_calls': {'A3': 0, 'A4': 0}}):
            with self.assertRaises(AssertionError):counters(body)
        self.assertEqual(counters({'ai_calls': {'A3': 2, 'A4': 1, 'A5': 0}})['A3'],2)

    def test_version_mismatch(self):
        with self.assertRaises(AssertionError):
            check_meta({'request_id':'r','catalog_version':'old','trace':[]},'new')

    def test_budget_anchor_and_slots(self):
        rows=[dict(item_id='001',slot='top',price=100,set_total_price=300,set_score=.5,
                   item_mean_score=.4,compatibility_score=.6,query_match_score=.65,budget_fit_score=.5,
                   curation_status='approved',image_url='/api/images/001?size=thumb'),
              dict(item_id='002',slot='pants',price=200,curation_status='flagged',image_url='/api/images/002?size=thumb')]
        validate_sets({'sets':[rows]},300,'001')
        with self.assertRaises(AssertionError):validate_sets({'sets':[rows]},299)
        with self.assertRaises(AssertionError):validate_sets({'sets':[rows]},300,'missing')
        with self.assertRaises(AssertionError):validate_sets({'sets':[]},300)

    def test_timeout_is_recorded_with_null_status(self):
        with tempfile.TemporaryDirectory() as directory, patch('tools.smoke_test.dotenv_values',return_value={'ADMIN_TOKEN':'test-only'}):
            audit=Audit('http://example.invalid',Path(directory))
            def fail(request):raise httpx.ReadTimeout('test',request=request)
            audit.client.close()
            audit.client=httpx.Client(transport=httpx.MockTransport(fail),base_url='http://example.invalid')
            with self.assertRaises(httpx.ReadTimeout):audit.call('timeout','GET','/health')
            row=json.loads((Path(directory)/'http.jsonl').read_text())
            self.assertIsNone(row['status_code'])
            self.assertEqual(row['error'],'ReadTimeout')
            self.assertTrue(row['request_id'] and row['ended_at'])
            self.assertNotIn('headers',row)
            audit.client.close()
