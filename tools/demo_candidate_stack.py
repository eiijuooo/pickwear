"""Loopback-only real API demo candidate; immutable published data, zero AI attempts."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'tmp/v1-demo-candidate-20261126'
SOURCE = ROOT / 'tmp/v1-price-stability-20261125'
NET = 'pw-demo-candidate-20261126'
PREFIX = 'demo-candidate:'
VERSION = 'v20261125-0215'
PORTS = {'rec-models': (20003, 8003), 'search-engine': (20002, 8002), 'api-gateway': (20000, 8000)}
MEMORY = {'rec-models': '800m', 'search-engine': '750m', 'api-gateway': '1100m'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def docker(*args):
    return subprocess.check_output(['docker', *args], encoding='utf-8', stderr=subprocess.STDOUT).strip()


def prepare():
    from dotenv import dotenv_values
    OUT.mkdir(exist_ok=True)
    if (OUT / 'runtime.env').exists():
        raise SystemExit('Existing isolation preserved. Use start, do not reset.')
    shutil.copytree(SOURCE / 'published-data', OUT / 'state')
    assert (OUT / 'state/index/current').read_text().strip() == VERSION
    private = {k: secrets.token_urlsafe(24) for k in ('OBJECT_STORE_ACCESS_KEY', 'OBJECT_STORE_SECRET_KEY', 'ADMIN_TOKEN')}
    config = {**private, 'APP_NAME': dotenv_values(ROOT / '.env')['APP_NAME'],
        'DATA_DIR': '/state', 'REDIS_URL': 'redis://redis:6379/0', 'REDIS_KEY_PREFIX': PREFIX,
        'SEARCH_ENGINE_URL': 'http://search-engine:8002', 'REC_MODELS_URL': 'http://rec-models:8003',
        'OBJECT_STORE_ENDPOINT': 'http://minio:9000', 'OBJECT_STORE_BUCKET': 'demo-candidate',
        'AI_DISABLED': '0', 'LLM_PROVIDER': 'gemini', 'LLM_API_KEY': 'isolated-invalid-placeholder',
        'QUERY_EMBEDDING_MODEL': 'gemini-embedding-2', 'EMBEDDING_DIM': '768',
        'GENERATION_MODEL': 'gemini-3.1-flash-lite', 'GENERATION_THINKING_LEVEL': 'MINIMAL',
        'AI_RUN_ID': NET, 'AI_RUN_EMBEDDING_LIMIT': '0', 'AI_RUN_GENERATION_LIMIT': '0',
        'AI_DAILY_LIMIT': '0', 'CT_RUN_EVAL': '0', 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
    (OUT / 'runtime.env').write_text(''.join(f'{k}={v}\n' for k, v in config.items()))
    (OUT / 'store.env').write_text(''.join(f'{k}={v}\n' for k, v in
        {**private, 'OBJECT_STORE_ENDPOINT': 'http://127.0.0.1:20010', 'OBJECT_STORE_BUCKET': 'demo-candidate'}.items()))
    (OUT / 'minio.env').write_text(f'MINIO_ROOT_USER={private["OBJECT_STORE_ACCESS_KEY"]}\nMINIO_ROOT_PASSWORD={private["OBJECT_STORE_SECRET_KEY"]}\n')
    write('guard.json', {'network': NET, 'prefix': PREFIX, 'catalog': VERSION,
        'real_provider_key': False, 'provider_limits': {'embedding': 0, 'generation': 0, 'daily': 0},
        'source_sha': read(SOURCE / 'images.json')['source_sha'], 'production_mounts': False})


def start():
    if (OUT / 'stack.json').exists():
        stack = read(OUT / 'stack.json')
        for row in stack.values():
            assert docker('inspect', row['name'], '--format', '{{.Id}}') == row['id']
            docker('start', row['name'])
        return
    docker('network', 'create', '--internal', NET)
    stack = {}
    def run(role, image, args, command=()):
        name = NET + '-' + role
        ident = docker('run', '-d', '--name', name, '--network', NET, '--network-alias', role,
                       *args, image, *command)
        stack[role] = {'name': name, 'id': ident, 'image': docker('inspect', name, '--format', '{{.Image}}')}
        # Published loopback ports need a routable bridge. Provider limits are also zero.
        docker('network', 'connect', 'bridge', name)
        write('stack.json', stack)
    for role, image, port, command in [
        ('redis', 'redis:7.4-alpine', '16410:6379', ['redis-server', '--appendonly', 'yes']),
        ('minio', 'pickwear-v1-recovery-minio:20261119', '20010:9000', ['server', '/data', '--quiet'])]:
        volume = NET + '-' + role
        docker('volume', 'create', volume)
        args = ['--memory', '256m', '-p', '127.0.0.1:' + port, '--mount', f'type=volume,source={volume},target=/data']
        if role == 'minio': args += ['--env-file', str(OUT / 'minio.env'), '--entrypoint', 'minio']
        run(role, image, args, command)
    image = read(SOURCE / 'images.json')['images']['backend']
    for role, (host, port) in PORTS.items():
        run(role, image, ['--memory', MEMORY[role], '--cpus', '2', '--env-file', str(OUT / 'runtime.env'),
            '-e', 'APP_ROLE=' + role, '-e', f'PORT={port}', '-p', f'127.0.0.1:{host}:{port}',
            '--mount', f'type=bind,source={OUT / "state"},target=/state,readonly'])
    print('Isolated API services started; no production containers touched.')


def seed():
    import redis
    import pyarrow.parquet as pq
    from dotenv import dotenv_values
    from common.ai_gateway import EMBEDDING_MODEL, DIMENSION, INPUT_PROTOCOL, image_input, PROMPTS
    from common.object_store import ObjectStore
    client = redis.Redis(host='127.0.0.1', port=16410)
    vectors = read(ROOT / 'tmp/railway-20261123/demo-final/cached-inputs.json')['vectors']
    text = (PROMPTS / 'embedding_text.txt').read_text(encoding='utf-8').strip() + ' 카키 바지 주말 산책'
    original = ROOT / 'output/railway-demo-20261204/테스트 바지.png'
    evidence = {'photo_sha': hashlib.sha256(original.read_bytes()).hexdigest(), 'caches': {}}
    for kind, payload, name in [('embed_text', text.encode(), 'text_embedding'),
                                ('embed_image', image_input(original.read_bytes()), 'photo_embedding')]:
        contract = json.dumps([EMBEDDING_MODEL, DIMENSION, INPUT_PROTOCOL, kind, hashlib.sha256(payload).hexdigest(), None], sort_keys=True)
        key = PREFIX + 'cache:query_embedding:' + hashlib.sha256(contract.encode()).hexdigest()
        # Only this new isolated Redis. No production cache or ledger is modified.
        created = client.set(key, json.dumps(vectors[name]), ex=86400 * 7, nx=True)
        evidence['caches'][kind] = {'key': key, 'created': bool(created), 'ttl': client.ttl(key)}
    store = ObjectStore(dotenv_values(OUT / 'store.env'))
    for attempt in range(40):
        try:
            store.ensure_bucket(); break
        except Exception:
            if attempt == 39: raise
            time.sleep(.25)
    # Existing local assets only; no supplier/network collection.
    assets = {}
    for folder in (SOURCE / 'visual/assets', ROOT / 'output/v1-choice-preview-20261125/assets'):
        for path in folder.glob('*.webp'):
            if path.stem.isdigit(): assets[path.stem] = path
    for path in (ROOT / 'output/v1-choice-preview-20261125/images').glob('*.image'):
        assets[path.stem] = path
    snapshot = {r['item_id']: r for r in pq.read_table(OUT / 'state/index' / VERSION / 'assets.snapshot.parquet').to_pylist()}
    for item_id, path in assets.items():
        key = snapshot[item_id]['thumb_key']
        if not store.head(key): store.put(key, path.read_bytes(), 'image/webp')
    evidence['seeded_image_ids'] = list(assets)
    write('seed-' + str(time.time_ns()) + '.json', evidence)
    print(json.dumps({'seeded_assets': len(assets), 'cache_ttl': [r['ttl'] for r in evidence['caches'].values()], 'provider_calls': 0}))


def stop():
    for row in reversed(list(read(OUT / 'stack.json').values())):
        assert row['name'].startswith(NET + '-')
        assert docker('inspect', row['name'], '--format', '{{.Id}}') == row['id']
        docker('stop', row['name'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['prepare', 'start', 'seed', 'stop'])
    globals()[p.parse_args().action]()
