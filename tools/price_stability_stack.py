"""Local-only price transition/measurement stack. No Railway mutations or AI keys."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'tmp/v1-price-stability-20261125'
NET = 'pw-price-stability-20261125'
SHA = '4ac79462fdee0379853b9d9624a1fe05ea960d64'
OLD, NEW = 'v20261119-2200', 'v20261125-0215'
ROLES = ('rec-models', 'search-engine', 'api-gateway')
PORTS = {'rec-models': 8003, 'search-engine': 8002, 'api-gateway': 8000}
HOST_PORTS = {'rec-models': 19903, 'search-engine': 19902, 'api-gateway': 19900}
ORIGIN = 'http://127.0.0.1:19980'
MEMORY = {'rec-models': '800m', 'search-engine': '750m', 'api-gateway': '1100m'}


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def save(name, value):
    OUT.mkdir(exist_ok=True)
    with (OUT / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)


def docker(*args):
    return subprocess.check_output(['docker', *args], encoding='utf-8', stderr=subprocess.STDOUT).strip()


def data(role):
    return OUT / 'states' / role


def prepare():
    OUT.mkdir(exist_ok=True)
    source = OUT / 'source'; source.mkdir()
    archive = OUT / 'source.tar'
    subprocess.run(['git', 'archive', '--output=' + str(archive), SHA], cwd=ROOT, check=True)
    with tarfile.open(archive) as f:
        f.extractall(source, filter='data')
    original = ROOT / 'tmp/v1-price-review-20261125/candidate-data'
    snapshot = ROOT / 'tmp/railway-functional-price-release-20261125/published-snapshot-data'
    for role in ROLES:
        d = data(role); (d / 'index').mkdir(parents=True)
        shutil.copytree(original / 'index' / OLD, d / 'index' / OLD)
        shutil.copytree(original / 'index' / NEW, d / 'index' / NEW)
        (d / 'index/current').write_text(OLD + '\n')
        (d / 'processed').mkdir()
        for name in ('items.parquet', 'item_persona_scores.parquet'):
            shutil.copy2(d / 'index' / OLD / name, d / 'processed' / name)
    shutil.copytree(snapshot, OUT / 'published-data')
    shutil.copy2(ROOT / 'tmp/v1-price-review-20261125/reviewed-plan.json', OUT / 'reviewed-plan.json')
    build_images(source, offline=True)


def build_images(source=None, offline=False):
    source = source or OUT / 'source'
    images = {}
    for kind in ('backend', 'frontend'):
        tag = f'pw-price-stability:{kind}-4ac7946'
        with (OUT / f'build-{kind}-{time.time_ns()}.log').open('x', encoding='utf-8') as log:
            subprocess.run(['docker', 'build', '--network=' + ('none' if offline else 'default'), '-f', str(source / f'infra/railway/{kind}.Dockerfile'),
                            '-t', tag, str(source)], stdout=log, stderr=subprocess.STDOUT, check=True)
        images[kind] = docker('image', 'inspect', tag, '--format', '{{.Id}}')
        print('built', kind, flush=True)
    save('images.json', {'source_sha': SHA, 'images': images})


def start():
    from dotenv import dotenv_values
    images = read(OUT / 'images.json')['images']
    docker('network', 'create', '--internal', NET)
    private = {k: secrets.token_urlsafe(24) for k in
               ('OBJECT_STORE_ACCESS_KEY', 'OBJECT_STORE_SECRET_KEY', 'SITE_PASSWORD', 'ADMIN_TOKEN')}
    env = {**private, 'APP_NAME': dotenv_values(ROOT / '.env')['APP_NAME'], 'AI_DISABLED': '1',
           'AI_RUN_ID': NET, 'AI_RUN_EMBEDDING_LIMIT': '0', 'AI_RUN_GENERATION_LIMIT': '0', 'AI_DAILY_LIMIT': '0',
           'REDIS_URL': 'redis://redis:6379/0', 'REDIS_KEY_PREFIX': 'stability:', 'DATA_DIR': '/state',
           'SEARCH_ENGINE_URL': 'http://search-engine:8002', 'REC_MODELS_URL': 'http://rec-models:8003',
           'OBJECT_STORE_ENDPOINT': 'http://minio:9000', 'OBJECT_STORE_BUCKET': 'stability', 'CT_RUN_EVAL': '0',
           'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
    envfile = OUT / 'runtime.env'
    envfile.write_text(''.join(f'{k}={v}\n' for k, v in env.items()), encoding='utf-8')
    (OUT / 'store.env').write_text(''.join(f'{k}={v}\n' for k, v in
        {**private, 'OBJECT_STORE_ENDPOINT': 'http://127.0.0.1:19910', 'OBJECT_STORE_BUCKET': 'stability'}.items()))
    minioenv = OUT / 'minio.env'
    minioenv.write_text(f'MINIO_ROOT_USER={private["OBJECT_STORE_ACCESS_KEY"]}\nMINIO_ROOT_PASSWORD={private["OBJECT_STORE_SECRET_KEY"]}\n')
    stack = {}
    for role, image, command, port in [
        ('redis', 'redis:7.4-alpine', ['redis-server', '--appendonly', 'yes'], '16400:6379'),
        ('minio', 'pickwear-v1-recovery-minio:20261119', ['server', '/data', '--quiet'], '19910:9000')]:
        name = NET + '-' + role; docker('volume', 'create', name)
        args = ['run', '-d', '--name', name, '--network', NET, '--network-alias', role, '--memory', '256m',
                '-p', '127.0.0.1:' + port, '--mount', f'type=volume,source={name},target=/data']
        if role == 'minio': args += ['--env-file', str(minioenv), '--entrypoint', 'minio']
        stack[role] = {'name': name, 'id': docker(*args, image, *command)}
        docker('network', 'connect', 'bridge', name)
    from common.object_store import ObjectStore
    store = ObjectStore(dotenv_values(OUT / 'store.env'))
    for _ in range(40):
        try: store.ensure_bucket(); break
        except Exception: time.sleep(.25)
    for role in (*ROLES, 'frontend'):
        name = NET + '-' + role
        args = ['run', '-d', '--name', name, '--network', NET, '--network-alias', role, '--env-file', str(envfile),
                '--memory', MEMORY.get(role, '128m'), '--cpus', '2', '-e', 'APP_ROLE=' + role,
                '-e', f'PORT={PORTS.get(role, 3000)}', '-e', 'GATEWAY_HOST=api-gateway', '-e', 'GATEWAY_PORT=8000']
        if role == 'frontend': args += ['-p', '127.0.0.1:19980:3000']
        else: args += ['--mount', f'type=bind,source={data(role)},target=/state,readonly',
                      '-p', f'127.0.0.1:{HOST_PORTS[role]}:{PORTS[role]}']
        image = images['frontend' if role == 'frontend' else 'backend']
        stack[role] = {'name': name, 'id': docker(*args, image), 'image': image}
        docker('network', 'connect', 'bridge', name)
    save('stack.json', stack)


def stop():
    stack = read(OUT / 'stack.json')
    if (OUT / 'cache-stack.json').exists():
        stack.update({'cache-' + k: v for k, v in read(OUT / 'cache-stack.json').items()})
    evidence = {}
    for role, row in reversed(list(stack.items())):
        assert row['name'].startswith(NET + '-')
        assert docker('inspect', row['name'], '--format', '{{.Id}}') == row['id']
        evidence[role] = json.loads(docker('inspect', row['name'], '--format', '{{json .State}}'))
        with (OUT / f'{role}-final-{time.time_ns()}.log').open('x', encoding='utf-8') as log:
            subprocess.run(['docker', 'logs', row['name']], stdout=log, stderr=subprocess.STDOUT)
        docker('stop', row['name'])
    save('stopped-' + str(time.time_ns()) + '.json', evidence)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'build_images', 'start', 'stop'])
    globals()[parser.parse_args().action]()
