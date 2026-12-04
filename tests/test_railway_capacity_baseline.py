"""Offline receipt guard: never adopt an unreviewed live deployment as baseline."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from railway_capacity_baseline import apply_verified_capacity


class CapacityBaselineTests(unittest.TestCase):
    def fixture(self):
        receipt=json.loads((ROOT/'docs/RAILWAY_PHOTO_CAPACITY_20261127.json').read_text(encoding='utf-8'))
        expected={'services':{r:deepcopy(v['before']) for r,v in receipt['roles'].items()},'volumes':['preserved']}
        expected['services']['frontend']={'deployment':'unchanged'}
        return expected,receipt

    def test_only_reviewed_roles_advance_without_mutating_prior_baseline(self):
        expected,receipt=self.fixture();before=deepcopy(expected)
        actual=apply_verified_capacity(expected,receipt)
        self.assertEqual(expected,before)
        self.assertEqual(actual['services']['frontend'],before['services']['frontend'])
        self.assertEqual(actual['volumes'],before['volumes'])
        self.assertEqual(actual['services']['search-engine']['deployment'],receipt['roles']['search-engine']['after']['deployment'])

    def test_changed_code_other_settings_or_larger_limit_are_rejected(self):
        for change in ('source','runtime','limit','baseline'):
            expected,receipt=self.fixture()
            if change=='source':receipt['roles']['api-gateway']['same_source']=False
            if change=='runtime':receipt['roles']['search-engine']['after_configuration']['usage_policy']['generation_limit']='104'
            if change=='limit':receipt['new_limit']+=1
            if change=='baseline':expected['services']['search-engine']['deployment']='unreviewed'
            with self.assertRaises(AssertionError):apply_verified_capacity(expected,receipt)
