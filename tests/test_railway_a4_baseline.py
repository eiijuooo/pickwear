import copy
import unittest
from tools.railway_a4_baseline import apply_verified_a4, ROLES


class A4BaselineTests(unittest.TestCase):
    def fixture(self):
        before = {'services': {r: {'service': r, 'deployment': 'old-' + r, 'image': 'old-image'} for r in (*ROLES, 'rec-models')}}
        receipt = {'pass': True, 'roles': {}, 'new_generation_limit': 34,
            'changed_variable_names': ['AI_RUN_GENERATION_LIMIT'], 'external_browser_pass': True,
            'supplier_success_cases': 3, 'other_services_unchanged': True, 'volumes_unchanged': True,
            'catalog_unchanged': True, 'authentication_unchanged': True}
        for role in ROLES:
            receipt['roles'][role] = {'before': copy.deepcopy(before['services'][role]),
                'after': {'service': role, 'deployment': 'new-' + role, 'image': 'new-image', 'status': 'SUCCESS'},
                'source_verified': True, 'other_variables_unchanged': True}
        return before, receipt

    def test_only_verified_roles_change(self):
        before, receipt = self.fixture(); result = apply_verified_a4(before, receipt)
        self.assertEqual(result['services']['rec-models'], before['services']['rec-models'])
        self.assertEqual(before['services']['frontend']['deployment'], 'old-frontend')
        self.assertEqual(result['services']['frontend']['deployment'], 'new-frontend')

    def test_reject_unverified_live_source_or_service(self):
        for field in ('source_verified', 'other_variables_unchanged'):
            before, receipt = self.fixture(); receipt['roles']['search-engine'][field] = False
            with self.assertRaises(AssertionError): apply_verified_a4(before, receipt)
        before, receipt = self.fixture(); receipt['roles']['frontend']['before']['image'] = 'different'
        with self.assertRaises(AssertionError): apply_verified_a4(before, receipt)

    def test_reject_missing_verification_or_new_allowance(self):
        for field in ('external_browser_pass', 'catalog_unchanged', 'authentication_unchanged', 'volumes_unchanged'):
            before, receipt = self.fixture(); receipt[field] = False
            with self.assertRaises(AssertionError): apply_verified_a4(before, receipt)
        before, receipt = self.fixture(); receipt['new_generation_limit'] = 100
        with self.assertRaises(AssertionError): apply_verified_a4(before, receipt)


if __name__ == '__main__': unittest.main()
