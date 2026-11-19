"""New isolated, outbound-network-disabled M6 services; retain all old volumes."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import httpx

ROOT = Path(__file__).resolve().parents[1]
NETWORK = 'pickwear-m6-isolated'
PREFIX = 'm6-eval-'
NAMESPACE = 'm6-eval:'
PORTS = {'gateway': 8010, 'search': 8012, 'rec': 8013, 'redis': 6396}


def docker(*args):
    return subprocess.run(['docker', *args], capture_output=True, text=True,
                          encoding='utf-8', check=True).stdout.strip()


def start():
    names = set(docker('ps', '-a', '--format', '{{.Names}}').splitlines())
    if any(PREFIX+role in names for role in PORTS):
        raise RuntimeError('M6 containers exist; inspect instead of overwriting')
    docker('network', 'create', '--internal', NETWORK)
    docker('volume', 'create', PREFIX+'redis-data')
    docker('run', '-d', '--name', PREFIX+'redis', '--network', NETWORK,
           '-p', '127.0.0.1:6396:6379', '-v', PREFIX+'redis-data:/data',
           'redis:7.4-alpine', 'redis-server', '--appendonly', 'yes')
    for role, image, module, port in (
        ('rec', 'pickwear-rec-models', 'rec_models', 8003),
        ('search', 'pickwear-search-engine', 'search_engine', 8002),
        ('gateway', 'pickwear-api-gateway', 'api_gateway', 8000)):
        args = ['run', '-d', '--name', PREFIX+role, '--network', NETWORK,
                '--read-only', '--tmpfs', '/tmp', '-p', f'127.0.0.1:{PORTS[role]}:{port}']
        settings = dict(DATA_DIR='/data', AI_DISABLED='1', REDIS_URL='redis://m6-eval-redis:6379/0',
                        REDIS_KEY_PREFIX=NAMESPACE, SEARCH_ENGINE_URL='http://m6-eval-search:8002',
                        REC_MODELS_URL='http://m6-eval-rec:8003', OBJECT_STORE_ENDPOINT='http://127.0.0.1:1')
        for key, value in settings.items(): args += ['-e', key+'='+value]
        for folder, target in [('data/index', '/data/index'), ('data/processed', '/data/processed'),
                               ('.env', '/app/.env'), ('persona', '/app/persona')]:
            args += ['-v', f'{ROOT/folder}:{target}:ro']
        for folder in ('common', 'search_engine', 'rec_models', 'api_gateway'):
            args += ['-v', f'{ROOT/folder}:/app/{folder}:ro']
        docker(*args, image, 'python', '-m', 'uvicorn', module+'.app:app', '--host', '0.0.0.0', '--port', str(port))
    # Internal-only networks deliberately do not expose ports on Docker Desktop.
    # The evaluation client runs on this same network and checks health there.
    print(json.dumps({'network': NETWORK, 'outbound_network_disabled': True, 'ports': PORTS,
                      'namespace': NAMESPACE, 'minio': 'not evaluated; intentionally unavailable'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('action', choices=['start', 'stop'])
    if parser.parse_args().action == 'start': start()
    else:
        for role in PORTS: docker('stop', PREFIX+role)
