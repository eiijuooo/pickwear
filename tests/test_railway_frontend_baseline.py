"""The preflight must not learn a deployment expectation from arbitrary live drift."""
from copy import deepcopy
import importlib.util
from pathlib import Path

import unittest

spec = importlib.util.spec_from_file_location('frontend_baseline', Path(__file__).resolve().parents[1] / 'tools/railway_frontend_baseline.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fixture():
    before = {'service': 'frontend-service', 'deployment': 'old', 'image': 'old-image'}
    expected = {'services': {'frontend': before, 'api-gateway': {'deployment': 'unchanged'}}, 'volumes': ['preserved']}
    receipt = {'pass': True, 'changed_roles': ['frontend'], 'before': before,
               'after': {**before, 'deployment': 'new', 'image': 'new-image', 'status': 'SUCCESS'},
               'source_sha': 'a' * 40, 'catalog_version': 'v20261125-0215',
               'actual_assets': ['verified-js', 'verified-css'], 'expected_assets': ['verified-js', 'verified-css'],
               'provider_counter_delta': {'A3': 0, 'A4': 0, 'A5': 0}}
    receipt.update({k: True for k in ('other_deployments_unchanged', 'volumes_unchanged',
                                     'variables_unchanged', 'external_browser_pass', 'local_browser_pass')})
    return expected, receipt


class FrontendBaselineTests(unittest.TestCase):
    def test_updates_only_verified_frontend_without_mutating_history(self):
        expected, receipt = fixture()
        before = deepcopy(expected)
        result = module.apply_verified_frontend(expected, receipt)
        self.assertEqual(expected, before)
        self.assertEqual(result['services']['frontend']['deployment'], 'new')
        self.assertEqual(result['services']['api-gateway'], expected['services']['api-gateway'])
        self.assertEqual(result['volumes'], expected['volumes'])

    def test_rejects_unverified_or_out_of_scope_release(self):
        for key, value in [('pass', False), ('changed_roles', ['frontend', 'api-gateway']),
            ('external_browser_pass', False), ('variables_unchanged', False), ('actual_assets', ['wrong']),
            ('provider_counter_delta', {'A3': 1}), ('catalog_version', 'unapproved')]:
            with self.subTest(key=key):
                expected, receipt = fixture()
                receipt[key] = value
                with self.assertRaises(AssertionError):
                    module.apply_verified_frontend(expected, receipt)

    def test_rejects_unrelated_previous_deployment(self):
        expected, receipt = fixture()
        receipt['before'] = {**receipt['before'], 'deployment': 'unknown'}
        with self.assertRaises(AssertionError):
            module.apply_verified_frontend(expected, receipt)

    def test_requires_a_contiguous_verified_release_chain(self):
        expected, first = fixture()
        second = deepcopy(first)
        second['before'] = deepcopy(first['after'])
        second['after'].update(deployment='step-flow', image='step-image')
        with self.assertRaises(AssertionError):
            module.apply_verified_frontend(expected, second)
        result = module.apply_verified_frontend(module.apply_verified_frontend(expected, first), second)
        self.assertEqual(result['services']['frontend']['deployment'], 'step-flow')
        self.assertEqual(expected['services']['frontend']['deployment'], 'old')
