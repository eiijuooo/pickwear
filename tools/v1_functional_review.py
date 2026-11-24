"""Bounded V1 review helpers. No production writes, restarts or provider calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'tmp/v1-functional-review-20261124'
REDIS = 'pickwear-functional-redis-20261124'
NETWORK = 'pickwear-functional-review-20261124'
PORTS = (16389, 19400, 19401, 19402, 19403)


def write(name, value):
    path = OUT / name
    assert not path.exists(), 'Preserve prior evidence: ' + name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True, encoding='utf-8').strip()


def local_state():
    ids = docker('ps', '-q', '--filter', 'label=com.docker.compose.project=pickwear').split()
    rows = json.loads(docker('inspect', *ids)) if ids else []
    return [{k: r[k] for k in ('Id', 'Name', 'Image', 'Mounts')} |
            {'started': r['State']['StartedAt'], 'status': r['State']['Status']} for r in rows]


def production(stage):
    from railway_demo_prepare import service_rows, remote, STATS
    from railway_demo_readiness import photo_cache, merge_baseline, compare_baseline, read, ORIGINAL_STATE, RELEASE_REPORT
    OUT.mkdir(exist_ok=True)
    assert stage in ('before', 'after')
    rows, volumes = service_rows()
    with ThreadPoolExecutor(max_workers=3) as pool:
        a = pool.submit(photo_cache, rows['api-gateway']['instance'])
        b = pool.submit(photo_cache, rows['search-engine']['instance'])
        c = pool.submit(remote, rows['api-gateway']['instance'], STATS)
        states = {'api-gateway': a.result(), 'search-engine': b.result()}
        ledger = c.result()
    assert all(s['usage'][kind]['effective_remaining'] == 0
               for s in states.values() for kind in ('embedding', 'generation'))
    assert states['api-gateway']['usage'] == states['search-engine']['usage']
    expected = merge_baseline(read(ROOT / ORIGINAL_STATE), read(ROOT / RELEASE_REPORT))
    comparison = compare_baseline(rows, volumes, expected)
    assert comparison['same_deployments_and_images'] and comparison['same_volume_ids_and_mounts']
    result = {'at': datetime.now(timezone.utc).isoformat(), 'services': rows, 'volumes': volumes,
              'ai_service_state': states, 'ledger': ledger, **comparison, 'local': local_state()}
    if stage == 'before':
        # Existing, unchanged PNG with product cards: negative upload/limit test, not a quality test.
        from common.ai_gateway import image_input, INPUT_PROTOCOL, EMBEDDING_MODEL, DIMENSION
        photo = ROOT / 'output/railway-demo-20261204/01-photo-results.png'
        body = photo.read_bytes()
        digest = hashlib.sha256(image_input(body)).hexdigest()
        contract = json.dumps([EMBEDDING_MODEL, DIMENSION, INPUT_PROTOCOL, 'embed_image', digest, None], sort_keys=True)
        key = 'cache:query_embedding:' + hashlib.sha256(contract.encode()).hexdigest()
        code = "from common.redis_state import RedisState;import json;s=RedisState();print(json.dumps({'present':s.get(" + repr(key) + ") is not None}))"
        result['uncached_photo'] = {'file': str(photo), 'sha256': hashlib.sha256(body).hexdigest(),
                                    'key': key, **remote(rows['search-engine']['instance'], code)}
        assert not result['uncached_photo']['present']
        result['git_head'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        result['protected'] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in (
            'frontend/dist/index.html', 'data/index/current', 'persona/persona_registry.json',
            'docs/RAILWAY_DEMO_ADDENDUM_20261124.md', 'docs/RAILWAY_DEMO_ADDENDUM_20261124.json')}
        result['tags'] = subprocess.check_output(['git', 'show-ref', '--tags'], cwd=ROOT, text=True)
    else:
        before = json.loads((OUT / 'production-before.json').read_text(encoding='utf-8'))
        result['provider_delta'] = {p: ledger['ai_calls'][p] - before['ledger']['ai_calls'][p] for p in ('A3', 'A4', 'A5')}
        assert not any(result['provider_delta'].values())
        canonical=lambda rows: sorted([{**r,'Mounts':sorted(r['Mounts'],key=lambda m:m['Destination'])}
                                       for r in rows],key=lambda r:r['Name'])
        assert canonical(result['local']) == canonical(before['local'])
        result['local_preserved_by_id_image_started_mounts']=True
        assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == v for p, v in before['protected'].items())
        assert subprocess.check_output(['git', 'show-ref', '--tags'], cwd=ROOT, text=True) == before['tags']
    write('production-' + stage + '.json', result)
    print(json.dumps({'stage': stage, 'services': len(rows), 'volumes': len(volumes),
                      'provider_delta': result.get('provider_delta'), 'caps_exhausted': True,
                      'uncached_photo': result.get('uncached_photo', {}).get('present')}))


def start():
    OUT.mkdir(exist_ok=True)
    assert not (OUT / 'workers.json').exists()
    for port in PORTS:
        with socket.socket() as s:
            assert s.connect_ex(('127.0.0.1', port)) != 0, 'occupied test port'
    folder = OUT / 'redis'; folder.mkdir(exist_ok=False)
    network = docker('network', 'create', NETWORK)
    container = docker('run', '-d', '--name', REDIS, '--network', NETWORK, '--memory', '256m', '--cpus', '1',
        '--label', 'pickwear.review=20261124', '-p', '127.0.0.1:16389:6379',
        '--mount', 'type=bind,source=' + str(folder) + ',target=/data',
        'redis:7.4-alpine', 'redis-server', '--appendonly', 'yes', '--maxmemory', '128mb',
        '--maxmemory-policy', 'noeviction')
    import redis
    sys.path.insert(0, str(ROOT))
    from common.ai_gateway import INPUT_PROTOCOL, DIMENSION, EMBEDDING_MODEL, image_input, PROMPTS
    from common.redis_state import RedisState
    from rec_models.bandit_store import BanditStore
    client = redis.Redis(host='127.0.0.1', port=16389, decode_responses=True)
    for _ in range(30):
        try:
            if client.ping(): break
        except redis.RedisError: time.sleep(.2)
    state = RedisState(BanditStore(client, 'guidance-integration:'))
    vectors = json.loads((ROOT / 'tmp/railway-20261123/demo-final/cached-inputs.json').read_text(encoding='utf-8'))['vectors']
    text = (PROMPTS / 'embedding_text.txt').read_text(encoding='utf-8').strip() + ' 카키 바지 주말 산책'
    photo = image_input((ROOT / 'output/railway-demo-20261204/테스트 바지.png').read_bytes())
    for kind, payload, name in [('embed_text', text.encode(), 'text_embedding'), ('embed_image', photo, 'photo_embedding')]:
        contract = json.dumps([EMBEDDING_MODEL, DIMENSION, INPUT_PROTOCOL, kind, hashlib.sha256(payload).hexdigest(), None], sort_keys=True)
        state.set('cache:query_embedding:' + hashlib.sha256(contract.encode()).hexdigest(), vectors[name], 86400)
    (OUT / 'faults.json').write_text('{}', encoding='utf-8')
    env = {**os.environ, 'PICKWEAR_GUIDANCE_TEST_DIR': str(OUT), 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
    records = []
    for role, port in [('rec', 19403), ('search', 19402), ('gateway', 19400)]:
        args = [sys.executable, '-X', 'utf8', str(ROOT / 'tools/search_guidance_http_runtime.py'),
                '--role', role, '--name', role, '--port', str(port), '--code-root', str(ROOT), '--search-port', '19401']
        with (OUT / (role + '.log')).open('x', encoding='utf-8') as stream:
            p = subprocess.Popen(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        records.append({'role': role, 'pid': p.pid, 'port': port})
    write('workers.json', {'workers': records, 'redis_container': container, 'network': network,
          'redis_version': client.info()['redis_version'], 'provider_allowed': False})
    print(json.dumps({'workers': records, 'redis_version': client.info()['redis_version']}))


def stop():
    record = json.loads((OUT / 'workers.json').read_text(encoding='utf-8'))
    for file in OUT.glob('diagnostic-workers*.json'):
        record['workers'] += json.loads(file.read_text(encoding='utf-8'))
    stopped = []
    for r in record['workers']:
        if stop_worker(r): stopped.append(r['pid'])
    if (OUT/'linux-container.json').exists():
        linux=json.loads((OUT/'linux-container.json').read_text(encoding='utf-8'))
        assert docker('inspect',linux['container'],'--format','{{.Id}}')==linux['id']
        docker('stop',linux['container'])
    if (OUT/'linux-redis.json').exists():
        redis_record=json.loads((OUT/'linux-redis.json').read_text(encoding='utf-8'))
        assert docker('inspect',redis_record['container'],'--format','{{.Id}}')==redis_record['id']
        docker('stop',redis_record['container'])
    assert docker('inspect', REDIS, '--format', '{{.Id}}') == record['redis_container']
    docker('stop', REDIS)  # Preserve the isolated data and container for evidence; no production volume operation.
    write('stopped.json', {'pids': stopped, 'redis_stopped': True})
    print(json.dumps({'stopped_test_workers': stopped, 'redis_stopped': True}))


def stop_worker(row):
    pid = int(row['pid'])
    command = f'Get-CimInstance Win32_Process -Filter "ProcessId = {pid}" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress'
    raw = subprocess.check_output(['powershell','-NoProfile','-Command',command],text=True,encoding='utf-8').strip()
    if not raw: return False
    process = json.loads(raw)
    assert 'search_guidance_http_runtime.py' in process['CommandLine'] and str(row['port']) in process['CommandLine']
    subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction Stop'],check=True)
    return True


def instrument():
    record = json.loads((OUT/'workers.json').read_text(encoding='utf-8'))
    previous = sorted(OUT.glob('diagnostic-workers*.json'),key=lambda p:p.stat().st_mtime)
    if previous: record['workers']=json.loads(previous[-1].read_text(encoding='utf-8'))
    stamp=str(int(time.time()))
    changed = []
    for row in record['workers']:
        assert stop_worker(row)
        args=[sys.executable,'-X','utf8',str(ROOT/'tools/search_guidance_http_runtime.py'),
              '--role',row['role'],'--name',row['role'],'--port',str(row['port']),
              '--code-root',str(ROOT),'--search-port','19401']
        env = {**os.environ, 'PICKWEAR_GUIDANCE_TEST_DIR':str(OUT), 'PICKWEAR_REDIS_DIAGNOSTICS':'1',
               'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1'}
        with (OUT/(row['role']+'-diagnostic-'+stamp+'.log')).open('x',encoding='utf-8') as stream:
            process = subprocess.Popen(args,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        changed.append({**row,'pid':process.pid})
    write('diagnostic-workers-'+stamp+'.json',changed)
    print(json.dumps(changed))


def linux():
    previous=sorted(OUT.glob('diagnostic-workers*.json'),key=lambda p:p.stat().st_mtime)
    for row in json.loads(previous[-1].read_text(encoding='utf-8')):stop_worker(row)
    name='pickwear-functional-linux-20261124'
    image='pickwear-functional-review:20261124'
    subprocess.run(['docker','build','-t',image,'-f','api_gateway/Dockerfile','.'],cwd=ROOT,check=True)
    args=['run','-d','--name',name,'--network',NETWORK,'--memory','3g','--cpus','2',
          '-p','127.0.0.1:19400:19400','-p','127.0.0.1:19402:19402',
          '-e','PICKWEAR_GUIDANCE_TEST_DIR=/app/test-output','-e','PICKWEAR_REDIS_DIAGNOSTICS=1',
          '-e',f'PICKWEAR_TEST_REDIS_HOST={REDIS}','-e','PICKWEAR_TEST_REDIS_PORT=6379',
          '-e','PICKWEAR_TEST_SEARCH_HOST=host.docker.internal','-e','PICKWEAR_TEST_BIND=0.0.0.0',
          '-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1']
    for source,target in [('tools','/app/tools'),('data/index','/app/data/index'),
                          ('data/processed','/app/data/processed'),
                          ('tmp/v1-search-guidance-20261124/assets','/app/tmp/v1-search-guidance-20261124/assets')]:
        args += ['--mount',f'type=bind,source={ROOT/source},target={target},readonly']
    args += ['--mount',f'type=bind,source={OUT},target=/app/test-output',image,'python','/app/tools/v1_functional_container.py']
    identifier=docker(*args)
    record={'container':name,'id':identifier,'image':docker('image','inspect',image,'--format','{{.Id}}'),
            'redis':REDIS,'ai_provider_allowed':False}
    write('linux-container.json',record);print(json.dumps(record))


def linux_redis():
    import redis
    docker('stop','pickwear-functional-linux-20261124')
    old=redis.Redis(host='127.0.0.1',port=16389)
    keys=list(old.scan_iter());pipe=old.pipeline()
    for key in keys:pipe.dump(key);pipe.pttl(key)
    values=pipe.execute()
    docker('stop',REDIS)
    docker('network','disconnect',NETWORK,REDIS)
    volume='pickwear-functional-redis-linux-20261124'
    docker('volume','create',volume)
    name=volume
    identifier=docker('run','-d','--name',name,'--network',NETWORK,'--network-alias',REDIS,
        '--memory','256m','-p','127.0.0.1:16389:6379','--mount',f'type=volume,source={volume},target=/data',
        'redis:7.4-alpine','redis-server','--appendonly','yes','--maxmemory','128mb','--maxmemory-policy','noeviction')
    new=redis.Redis(host='127.0.0.1',port=16389)
    for _ in range(30):
        try:
            if new.ping():break
        except redis.RedisError:time.sleep(.2)
    pipe=new.pipeline()
    for i,key in enumerate(keys):
        body,ttl=values[i*2:i*2+2]
        if body is not None:pipe.restore(key,max(ttl,1) if ttl>=0 else 0,body)
    restored=len(pipe.execute())
    record={'container':name,'id':identifier,'volume':volume,'copied_test_keys':restored,
            'original_test_container_preserved':REDIS,'version':new.info()['redis_version']}
    write('linux-redis.json',record)
    docker('start','pickwear-functional-linux-20261124')
    print(json.dumps(record))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['before', 'after', 'start', 'stop', 'instrument', 'linux', 'linux-redis'])
    action = parser.parse_args().action
    if action in ('before','after'):production(action)
    else:{'start':start,'stop':stop,'instrument':instrument,'linux':linux,'linux-redis':linux_redis}[action]()
