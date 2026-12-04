"""A readiness baseline must not silently learn arbitrary production drift."""
from copy import deepcopy
from pathlib import Path
import unittest
from tools.railway_member_baseline import apply_verified_member,load_verified_member,SOURCE
from tools.railway_thin_top_baseline import load_verified_thin_top

ROOT=Path(__file__).resolve().parents[1]


class MemberBaselineTests(unittest.TestCase):
    def setUp(self):
        self.receipt=load_verified_member(ROOT)
        self.expected={'services':load_verified_thin_top(ROOT)['operating']['services']}

    def test_only_two_verified_roles_advance(self):
        before=deepcopy(self.expected);result=apply_verified_member(self.expected,self.receipt)
        self.assertEqual(self.expected,before)
        for role,row in result['services'].items():
            if role in ('api-gateway','frontend'):
                self.assertEqual(row['image'],self.receipt['services'][role]['image'])
                self.assertEqual(self.receipt['source_by_role'][role],SOURCE)
            else:self.assertEqual(row,before['services'][role])

    def test_incomplete_or_different_scope_rejected(self):
        changes=[('external_verified',False),('local_services_changed',True),('source_sha','other'),
                 ('selection_policy','complete-style-v2'),('catalog','other'),('labels',25),('bonus',.08)]
        for key,value in changes:
            with self.subTest(key=key):
                bad=deepcopy(self.receipt);bad[key]=value
                with self.assertRaises(AssertionError):apply_verified_member(self.expected,bad)

    def test_wrong_predecessor_or_unrelated_service_rejected(self):
        for role in ('api-gateway','rec-models'):
            with self.subTest(role=role):
                bad=deepcopy(self.expected);bad['services'][role]['image']='unexpected'
                with self.assertRaises(AssertionError):apply_verified_member(bad,self.receipt)

    def test_non_success_or_unapproved_role_source_rejected(self):
        bad=deepcopy(self.receipt);bad['services']['frontend']['status']='BUILDING'
        with self.assertRaises(AssertionError):apply_verified_member(self.expected,bad)
        bad=deepcopy(self.receipt);bad['source_by_role']['api-gateway']='other'
        with self.assertRaises(AssertionError):apply_verified_member(self.expected,bad)


if __name__=='__main__':unittest.main()
