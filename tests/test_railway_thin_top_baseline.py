import copy
import unittest
from pathlib import Path
from tools.railway_thin_top_baseline import load_verified_thin_top, apply_verified_thin_top
from tools.railway_outfit_followup_baseline import load_verified_followup

ROOT=Path(__file__).resolve().parents[1]


class ThinTopBaselineTests(unittest.TestCase):
    def setUp(self):
        self.receipt=load_verified_thin_top(ROOT)
        self.expected={'services':load_verified_followup(ROOT)['operating']['services']}

    def test_two_roles_only_and_previous_receipts_unchanged(self):
        before=copy.deepcopy(self.expected)
        result=apply_verified_thin_top(self.expected,self.receipt)
        self.assertEqual(self.expected,before)
        for role in result['services']:
            if role not in ('api-gateway','frontend'):
                self.assertEqual(result['services'][role],before['services'][role])
        self.assertEqual(result['services']['api-gateway']['deployment'],self.receipt['operating']['services']['api-gateway']['deployment'])

    def test_V2_and_false_release_rejected(self):
        for key,value in [('outfit_policy','complete-style-v2'),('checks_complete',False),('catalog_version','v19')]:
            changed=copy.deepcopy(self.receipt);changed['operating'][key]=value
            with self.assertRaises(AssertionError):apply_verified_thin_top(self.expected,changed)

    def test_rollback_must_be_current_939_success(self):
        changed=copy.deepcopy(self.receipt);changed['rollback']['services']['frontend']['image']='old-7dbae-image'
        with self.assertRaises(AssertionError):apply_verified_thin_top(self.expected,changed)
