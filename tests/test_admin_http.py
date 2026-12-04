import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from api_gateway.app import create_app
from common.redis_state import StateUnavailable


class FaultState:
    prefix='isolated:'
    def run(self,*_):raise StateUnavailable('fault injection')
    def key(self,key):return self.prefix+key


class FakeClient:
    async def aclose(self):pass


class AdminHTTPTests(unittest.TestCase):
    def service(self):
        return SimpleNamespace(catalog=SimpleNamespace(version='v-test'),state=FaultState(),
                               client=SimpleNamespace(client=FakeClient()),admin_catalog={'human_error_rate':{'value':None}})
    def test_missing_and_wrong_auth_metadata(self):
        with patch('api_gateway.admin.configuration',return_value={'ADMIN_TOKEN':'unit-only'}):
            with TestClient(create_app(self.service())) as client:
                for headers in ({},{'X-Admin-Token':'wrong'}):
                    result=client.get('/api/admin/stats',headers=headers)
                    self.assertEqual(result.status_code,401)
                    self.assertTrue(all(k in result.json() for k in ('trace','request_id','catalog_version')))
    def test_new_post_routes_require_auth(self):
        with patch('api_gateway.admin.configuration',return_value={'ADMIN_TOKEN':'unit-only'}):
            with TestClient(create_app(self.service())) as client:
                for path in ('recommend-preview','onboarding-compare'):
                    response=client.post('/api/admin/'+path,json={})
                    self.assertEqual(response.status_code,401)
                    self.assertTrue(all(k in response.json() for k in ('trace','request_id','catalog_version')))

    def test_empty_config_always_denies(self):
        with patch('api_gateway.admin.configuration',return_value={'ADMIN_TOKEN':''}):
            with TestClient(create_app(self.service())) as client:
                self.assertEqual(client.get('/api/admin/stats').status_code,401)
    def test_redis_down_is_null_503(self):
        with patch('api_gateway.admin.configuration',return_value={'ADMIN_TOKEN':'unit-only'}):
            with TestClient(create_app(self.service())) as client:
                result=client.get('/api/admin/stats',headers={'X-Admin-Token':'unit-only'})
                self.assertEqual(result.status_code,503);self.assertIsNone(result.json()['value'])
                self.assertEqual(result.json()['degraded'],['redis'])
    def test_published_catalog_survives_redis_fault(self):
        with patch('api_gateway.admin.configuration',return_value={'ADMIN_TOKEN':'unit-only'}):
            with TestClient(create_app(self.service())) as client:
                result=client.get('/api/admin/catalog',headers={'X-Admin-Token':'unit-only'})
                self.assertEqual(result.status_code,200);self.assertIsNone(result.json()['human_error_rate']['value'])
if __name__=='__main__':unittest.main()
