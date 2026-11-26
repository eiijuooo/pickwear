"""Run only the opt-in frontend image against the existing isolated demo stack."""
import json
from pathlib import Path
import secrets
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/v1-demo-polish-20261126'
IMAGE = 'pickwear-demo-candidate-polish:20261126'
NETWORK = 'pw-demo-candidate-20261126'


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    if (OUT / 'production.json').exists():
        raise SystemExit('Existing production-style test container preserved; inspect before restarting.')
    env = OUT / 'frontend.env'
    if not env.exists():
        env.write_text(f'SITE_PASSWORD={secrets.token_urlsafe(30)}\nGATEWAY_HOST=api-gateway\nGATEWAY_PORT=8000\nPORT=3000\n', encoding='utf-8')
    name = 'pw-demo-polish-frontend-' + str(int(time.time()))
    ident = docker('run', '-d', '--name', name, '--network', NETWORK, '--memory', '128m',
                   '-p', '127.0.0.1:19683:3000', '--env-file', str(env), IMAGE)
    docker('network', 'connect', 'bridge', name)
    value = {'name': name, 'id': ident, 'image': docker('inspect', name, '--format', '{{.Image}}'),
             'origin': 'http://127.0.0.1:19683', 'proxy': 'unchanged Railway nginx template',
             'private_test_config': 'frontend.env', 'real_provider_key': False}
    (OUT / 'production.json').write_text(json.dumps(value, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in value.items() if k != 'private_test_config'}))
