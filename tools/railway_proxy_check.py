"""Disposable proxy integration check. Never starts or calls local app services."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/railway-20261123'
NETWORK = 'railway-proxy-check-20261123'
FRONTEND = NETWORK + '-frontend'
UPSTREAM = NETWORK + '-upstream'
PORT = 13023
STUB = '''from http.server import BaseHTTPRequestHandler,HTTPServer
import json
class Handler(BaseHTTPRequestHandler):
 def do_GET(self): self.respond()
 def do_POST(self): self.respond()
 def log_message(self,*args): pass
 def respond(self):
  body=self.rfile.read(int(self.headers.get('Content-Length','0')))
  value={'path':self.path,'method':self.command,'body':body.decode(),
         'auth_removed':not self.headers.get('Authorization'),
         'admin_removed':not self.headers.get('X-Admin-Token')}
  data=json.dumps(value).encode();self.send_response(200)
  self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
HTTPServer(('0.0.0.0',8000),Handler).serve_forever()
'''


def docker(*args, **kwargs):
    result = subprocess.run(['docker', *args], text=True, encoding='utf-8',
                            capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(result.stderr[:1500])
    return result.stdout


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'echo.py').write_text(STUB, encoding='utf-8')
    password = secrets.token_urlsafe(24)
    basic = 'Basic ' + base64.b64encode(('viewer:' + password).encode()).decode()
    def request(path, *, auth=True, body=None):
        client = http.client.HTTPConnection('127.0.0.1', PORT, timeout=10)
        headers = {'Authorization': basic} if auth else {}
        headers['X-Admin-Token'] = 'test-only-strip'
        client.request('POST' if body is not None else 'GET', path, body=body, headers=headers)
        response = client.getresponse()
        result = response.status, response.read()
        client.close()
        return result
    evidence = {'scope': 'isolated Docker proxy + echo server, not customer E2E', 'checks': {}}
    created = []
    try:
        docker('network', 'create', NETWORK)
        created.append('network')
        docker('run', '-d', '--name', UPSTREAM, '--network', NETWORK,
               '--network-alias', 'railway-test-upstream',
               '--mount', f'type=bind,source={OUT / "echo.py"},target=/echo.py,readonly',
               'python:3.12-slim', 'python', '/echo.py')
        created.append(UPSTREAM)
        docker('run', '-d', '--name', FRONTEND, '--network', NETWORK,
               '-p', f'127.0.0.1:{PORT}:3000', '-e', 'SITE_PASSWORD',
               '-e', 'GATEWAY_HOST=railway-test-upstream',
               'pickwear-railway-frontend:20261123',
               env={**os.environ, 'SITE_PASSWORD': password})
        created.append(FRONTEND)
        for _ in range(30):
            try:
                if request('/readyz', auth=False)[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(.3)
        assert request('/', auth=False)[0] == 401
        assert request('/health', auth=False)[0] == 401
        assert request('/api/personas', auth=False)[0] == 401
        evidence['checks']['authentication'] = True
        for path in ('/api/admin', '/api/admin/stats', '/api/%61dmin/stats'):
            assert request(path)[0] == 404, path
        evidence['checks']['admin_block'] = True
        payload = '{"user_id":"proxy-only","value":"test"}'
        status, body = request('/api/onboarding/select?x=1&y=two', body=payload)
        data = json.loads(body)
        assert status == 200 and data['path'] == '/api/onboarding/select?x=1&y=two'
        assert data['method'] == 'POST' and data['body'] == payload
        assert data['auth_removed'] and data['admin_removed']
        evidence['checks']['post_uri_query_headers'] = True
        assert json.loads(request('/api/images/123?size=thumb')[1])['path'].endswith('?size=thumb')
        evidence['checks']['image_query'] = True
        assert request('/api/personalized-search', body='x' * (8 * 1024 * 1024 + 1))[0] == 413
        evidence['checks']['upload_limit_8_mib'] = True
        assert request('/client/route')[1] == request('/')[1]
        evidence['checks']['spa_refresh'] = True
        hashes = docker('exec', FRONTEND, 'sh', '-c',
                        'sha256sum /usr/share/nginx/html/index.html /usr/share/nginx/html/assets/*')
        evidence['static_sha256'] = hashes.splitlines()
        evidence['pass'] = True
    except Exception as error:
        evidence['error'] = str(error)
        raise
    finally:
        (OUT / 'proxy-check.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        for name in reversed(created):
            if name == 'network':
                docker('network', 'rm', NETWORK)
            else:
                docker('rm', '-f', name)
    print(json.dumps(evidence))


if __name__ == '__main__':
    main()
