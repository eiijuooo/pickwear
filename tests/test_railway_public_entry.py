"""Execute the startup auth selection; no server or provider is started."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASH = Path('C:/Program Files/Git/bin/bash.exe') if os.name == 'nt' else shutil.which('sh')


class PublicEntryTests(unittest.TestCase):
    def select_auth(self, overrides):
        # Execute the real startup prefix. Stop before filesystem or nginx work.
        source = (ROOT/'infra/railway/frontend-start.sh').read_text()
        prefix = source.split(': "${GATEWAY_HOST:=', 1)[0]
        script = prefix + '\nprintf "%s" "$SITE_AUTH_REALM"\n'
        env = {k:v for k,v in os.environ.items() if k not in ('SITE_AUTH_ENABLED', 'SITE_PASSWORD')}
        env.update(overrides)
        return subprocess.run([str(BASH), '-s'], input=script, env=env,
                              text=True, capture_output=True)

    def test_default_is_closed_and_requires_password(self):
        self.assertNotEqual(self.select_auth({}).returncode, 0)
        result = self.select_auth({'SITE_PASSWORD':'local-test-only'})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '"Private demonstration"')

    def test_public_entry_is_explicit_and_invalid_values_fail(self):
        result = self.select_auth({'SITE_AUTH_ENABLED':'0'})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, 'off')
        self.assertNotEqual(self.select_auth({'SITE_AUTH_ENABLED':'false'}).returncode, 0)

    def test_both_configs_pass_real_nginx_syntax_check(self):
        if os.name != 'nt':
            self.skipTest('Archived Windows nginx cannot run on this OS; native nginx -t required')
        nginx = ROOT/'tmp/member-mobile-runtime/nginx-1.28.3/nginx.exe'
        if not nginx.exists():
            self.skipTest('Windows nginx is not installed; runtime nginx -t still required')
        template = (ROOT/'infra/railway/frontend.conf.template').read_text()
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as directory:
            folder = Path(directory)
            (folder/'logs').mkdir()
            (folder/'temp').mkdir()
            for enabled in ('0', '1'):
                realm = self.select_auth({'SITE_AUTH_ENABLED':enabled, 'SITE_PASSWORD':'local-test-only'})
                self.assertEqual(realm.returncode, 0, realm.stderr)
                body = template
                for key,value in {'PORT':'19899','RESOLVERS':'127.0.0.1','GATEWAY_HOST':'127.0.0.1',
                                  'GATEWAY_PORT':'19898','ACCOUNT_PROXY_SECRET':'a'*64,
                                  'SITE_AUTH_REALM':realm.stdout}.items():
                    body = body.replace('${'+key+'}', value)
                body = body.replace('/usr/share/nginx/html', 'html')
                body = body.replace('/tmp/site.htpasswd', 'test.htpasswd')
                (folder/'nginx.conf').write_text('events {}\nhttp {\n'+body+'\n}', encoding='utf8')
                result = subprocess.run([str(nginx), '-p', './', '-c', 'nginx.conf', '-t'],
                                        cwd=folder, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('location ^~ /api/admin/ { return 404; }', template)
        self.assertIn('proxy_set_header X-Admin-Token "";', template)
        self.assertIn('proxy_set_header X-Account-Proxy-Key "${ACCOUNT_PROXY_SECRET}";', template)


if __name__ == '__main__':
    unittest.main()
