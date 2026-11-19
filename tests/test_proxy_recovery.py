"""Guard ingress semantics while changing Docker DNS resolution."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ProxyRecoveryContractTests(unittest.TestCase):
    def test_uri_query_and_limits_are_not_rewritten(self):
        for path in ('frontend/nginx.conf','frontend/production/routes.conf'):
            text=(ROOT/path).read_text()
            self.assertEqual(text.count('proxy_pass http://$gateway_address;'),2)
            self.assertNotIn('$request_uri',text)
            self.assertNotIn('rewrite ',text)
            self.assertIn('client_max_body_size 8m;',text)
            self.assertNotIn('proxy_read_timeout',text)
            self.assertNotIn('proxy_connect_timeout',text)
            self.assertNotIn('error_page',text)
            self.assertEqual(text.count('proxy_intercept_errors off;'),2)
    def test_auth_and_forwarded_headers_preserved(self):
        local=(ROOT/'frontend/nginx.conf').read_text();prod=(ROOT/'frontend/production/routes.conf').read_text()
        self.assertIn('proxy_set_header Host $host;',local)
        self.assertIn('proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;',local)
        self.assertIn('auth_basic_user_file /tmp/site.htpasswd;',prod)
        self.assertNotIn('auth_basic off',prod)
        self.assertEqual(prod.count('proxy_set_header Authorization "";'),2)
    def test_runtime_dns_uses_docker_resolver_only(self):
        for path in ('frontend/nginx.conf','frontend/production/routes.conf'):
            text=(ROOT/path).read_text()
            self.assertIn('resolver 127.0.0.11 valid=5s ipv6=off;',text)
            self.assertIn('set $gateway_address api-gateway:8000;',text)
            self.assertNotIn('8.8.8.8',text)
