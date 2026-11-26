"""Start/stop only the loopback candidate nginx; preserve prior containers/images."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/v1-demo-state-20261126'
PRIOR = ROOT / 'tmp/v1-demo-polish-20261126/production.json'
IMAGE = 'pickwear-demo-candidate-state:20261126'
NETWORK = 'pw-demo-candidate-20261126'


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()


def checked(row):
    assert row['name'].startswith(('pw-demo-state-frontend-', 'pw-demo-polish-frontend-'))
    assert docker('inspect', row['name'], '--format', '{{.Id}}') == row['id']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['start', 'stop', 'status'])
    action = parser.parse_args().action
    OUT.mkdir(exist_ok=True)
    current = OUT / 'runtime.json'
    prior = json.loads((current if current.exists() else PRIOR).read_text())
    checked(prior)
    if action == 'status':
        print(json.dumps({**prior, 'running': docker('inspect', prior['name'], '--format', '{{.State.Running}}')}))
        return
    if action == 'stop':
        docker('stop', prior['name'])
        print('Stopped only ' + prior['name'])
        return
    image = docker('image', 'inspect', IMAGE, '--format', '{{.Id}}')
    if current.exists() and prior['image'] == image:
        docker('start', prior['name'])
        row = prior
    else:
        docker('stop', prior['name'])
        name = 'pw-demo-state-frontend-' + str(time.time_ns())
        try:
            ident = docker('run', '-d', '--name', name, '--network', NETWORK, '--memory', '128m',
                           '-p', '127.0.0.1:19683:3000', '--env-file', str(PRIOR.parent / 'frontend.env'), image)
            docker('network', 'connect', 'bridge', name)
        except Exception:
            docker('start', prior['name'])
            raise
        row = {'name': name, 'id': ident, 'image': image, 'origin': 'http://127.0.0.1:19683',
               'previous': {'name': prior['name'], 'id': prior['id'], 'image': prior['image']}}
        (OUT / (name + '.json')).write_text(json.dumps(row, indent=2))
        current.write_text(json.dumps(row, indent=2))
    for _ in range(30):
        try:
            with urllib.request.urlopen(row['origin'] + '/readyz', timeout=2) as response:
                if response.status == 200:
                    print(json.dumps(row))
                    return
        except OSError:
            time.sleep(.3)
    raise SystemExit('Candidate readiness failed; prior container/image remains preserved.')


if __name__ == '__main__':
    main()
