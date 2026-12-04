import json
import unittest
import io
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
import runpy
import sys
from unittest.mock import patch
from tools.catalog_readiness import assess, probe_code, ROLES


class CatalogReadinessTest(unittest.TestCase):
    def fixtures(self, version='new'):
        body = {'status': 'ok', 'catalog_version': version,
                'dependencies': dict.fromkeys(('search', 'rec', 'redis', 'minio'), True)}
        rows = {r: {'pointer': version, 'manifest_version': version, 'published': True,
                    'manifest_sha256': 'hash', 'health_status': 200, 'health': deepcopy(body)} for r in ROLES}
        return rows, {'status': 200, 'body': body}

    def test_complete_forward_and_rollback(self):
        for version in ('new', 'old'):
            rows, external = self.fixtures(version)
            self.assertTrue(assess(rows, version, external, 'hash')['ready'])

    def test_pointer_and_success_status_cannot_hide_old_memory(self):
        rows, external = self.fixtures()
        rows['search-engine']['health']['catalog_version'] = 'old'
        self.assertFalse(assess(rows, 'new', external)['ready'])

    def test_ssh_failure_is_not_successful_readiness(self):
        rows, external = self.fixtures()
        rows['search-engine'] = {'observation_error': 'RuntimeError', 'deployment_status': 'SUCCESS'}
        self.assertIn('search-engine:observation_failed', assess(rows, 'new', external)['reasons'])

    def test_manifest_or_customer_proxy_failure_blocks_completion(self):
        for field, value in [('manifest_version', 'old'), ('published', False), ('manifest_sha256', 'other')]:
            rows, external = self.fixtures()
            rows['search-engine'][field] = value
            self.assertFalse(assess(rows, 'new', external, 'hash')['ready'])
        rows, external = self.fixtures()
        external['status'] = 502
        self.assertFalse(assess(rows, 'new', external)['ready'])

    def test_http_200_degraded_and_missing_role_are_not_ready(self):
        rows, external = self.fixtures()
        rows['api-gateway']['health']['dependencies']['search'] = False
        self.assertFalse(assess(rows, 'new', external)['ready'])
        rows, external = self.fixtures()
        rows.pop('rec-models')
        self.assertFalse(assess(rows, 'new', external)['ready'])

    def test_application_connection_failure_is_not_an_ssh_error(self):
        from urllib.error import URLError
        out = io.StringIO()
        with patch.dict('os.environ', {'DATA_DIR': '/missing-test-root'}), patch(
                'urllib.request.urlopen', side_effect=URLError('secret transport text')), redirect_stdout(out):
            exec(probe_code(8002), {})
        result = json.loads(out.getvalue())
        self.assertEqual(result['health_error'], 'URLError')
        self.assertNotIn('observation_error', result)
        self.assertNotIn('secret transport text', out.getvalue())

    def test_command_exit_status_blocks_incomplete_observation(self):
        # Exercise the actual CLI without network, credential reads or evidence writes.
        root = Path(__file__).resolve().parents[1]
        with patch.object(sys, 'path', [str(root / 'tools'), *sys.path]):
            import railway_demo_prepare
            import railway_functional_price_release
            import catalog_readiness
            for broken in (True, False):
                rows, external = self.fixtures('new')
                if broken:
                    rows['search-engine'] = {'health_error': 'URLError'}
                services = {r: {'instance': r, 'status': 'SUCCESS'} for r in ROLES}
                argv = ['railway_price_publish.py', 'probe', '--label', 'test',
                        '--expected-version', 'new', '--expected-manifest-sha', 'hash']
                with patch.object(sys, 'argv', argv), patch.object(
                    railway_demo_prepare, 'service_rows', return_value=(services, [])), patch.object(
                    railway_demo_prepare, 'remote', side_effect=lambda instance, code: rows[instance]), patch.object(
                    railway_functional_price_release, 'save') as save, patch.object(
                    catalog_readiness, 'external_health', return_value=external), patch(
                    'dotenv.dotenv_values', return_value={'DEMO_PASSWORD': 'test-only'}), redirect_stdout(io.StringIO()):
                    if broken:
                        with self.assertRaises(SystemExit) as caught:
                            runpy.run_path(str(root / 'tools/railway_price_publish.py'), run_name='__main__')
                        self.assertEqual(caught.exception.code, 1)
                    else:
                        runpy.run_path(str(root / 'tools/railway_price_publish.py'), run_name='__main__')
                    self.assertEqual(save.call_args.args[1]['ready'], not broken)


if __name__ == '__main__':
    unittest.main()
