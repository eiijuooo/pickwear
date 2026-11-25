"""Observe every isolated price switch, including pending startup and HTTP failures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from threading import Event, Thread
import time

import httpx
from dotenv import dotenv_values
from price_stability_stack import OUT, NET, OLD, NEW, ROLES, HOST_PORTS, ORIGIN, data, docker, save
from catalog_readiness import assess
from common.object_store import ObjectStore
from data_pipeline.price_catalog import activate, rollback
from data_pipeline.price_contract import digest

POLL_SECONDS = .25
READY_SECONDS = 80


def health(url, auth=None):
    at = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    try:
        r = httpx.get(url + '/health', auth=auth, trust_env=False, timeout=2)
        return {'at': at, 'status': r.status_code, 'body': r.json(), 'ms': (time.perf_counter()-start)*1000}
    except (httpx.HTTPError, ValueError) as e:
        return {'at': at, 'status': None, 'error_type': type(e).__name__, 'ms': (time.perf_counter()-start)*1000}


def snapshot(auth, pool):
    futures = {r: pool.submit(health, f'http://127.0.0.1:{HOST_PORTS[r]}') for r in ROLES}
    external = pool.submit(health, ORIGIN, auth)
    rows = {}
    for role, future in futures.items():
        pointer = (data(role) / 'index/current').read_text().strip()
        manifest = (data(role) / 'index' / pointer / 'manifest.json').read_bytes()
        meta = json.loads(manifest); observed = future.result()
        rows[role] = {'pointer': pointer, 'manifest_sha256': hashlib.sha256(manifest).hexdigest(),
                      'manifest_version': meta['catalog_version'], 'published': meta['published'],
                      'health_status': observed.get('status'), 'health': observed.get('body', {}),
                      'health_observation': observed}
    try:
        r = httpx.post(ORIGIN + '/api/personalized-search', auth=auth, trust_env=False, timeout=5,
                       json={'user_id': 'isolated-transition', 'query': '바지', 'top_k': 12})
        body = r.json()
        search = {'status': r.status_code, 'catalog_version': body.get('catalog_version'),
                  'request_id': body.get('request_id'), 'error': body.get('error'), 'trace': body.get('trace'),
                  'items': [{k: item.get(k) for k in ('item_id', 'price')} for item in body.get('similarity_results', [])]}
    except (httpx.HTTPError, ValueError) as e:
        search = {'status': None, 'error_type': type(e).__name__}
    return {'at': datetime.now(timezone.utc).isoformat(), 'roles': rows, 'external': external.result(), 'search': search}


def transition(action, label):
    expected = NEW if action == 'activate' else OLD
    auth = ('viewer', dotenv_values(OUT / 'runtime.env')['SITE_PASSWORD'])
    store = ObjectStore(dotenv_values(OUT / 'store.env'))
    stopped = Event(); phase = {'name': 'before'}; result = {'action': action, 'expected': expected, 'events': []}
    path = OUT / (label + '-timeline.jsonl')
    def monitor():
        with path.open('x', encoding='utf-8') as f, ThreadPoolExecutor(max_workers=4) as pool:
            while not stopped.is_set():
                row = snapshot(auth, pool); row['phase'] = phase['name']
                row['decision'] = assess(row['roles'], expected, row['external'])
                f.write(json.dumps(row, ensure_ascii=False) + '\n'); f.flush()
                stopped.wait(POLL_SECONDS)
    thread = Thread(target=monitor); thread.start()
    try:
        for role in ROLES:
            phase['name'] = role + ':pointer'
            event = {'role': role, 'at': datetime.now(timezone.utc).isoformat()}
            event['switch'] = (activate(data(role), NEW, digest(OUT / 'reviewed-plan.json'), OLD, store)
                               if action == 'activate' else rollback(data(role), NEW, store))
            # Preserve a measurable pointer-new/memory-old interval, not a readiness success.
            time.sleep(1)
            phase['name'] = role + ':restart'
            event['restart_at'] = datetime.now(timezone.utc).isoformat()
            docker('restart', NET + '-' + role)
            deadline = time.monotonic() + READY_SECONDS
            while time.monotonic() < deadline:
                observed = health(f'http://127.0.0.1:{HOST_PORTS[role]}')
                if observed.get('status') == 200 and observed.get('body', {}).get('catalog_version') == expected:
                    event['loaded_at'] = observed['at']; event['health'] = observed; break
                time.sleep(POLL_SECONDS)
            else: raise RuntimeError(role + ' did not load expected catalog')
            event['container'] = json.loads(docker('inspect', NET + '-' + role, '--format', '{{json .State}}'))
            result['events'].append(event)
        phase['name'] = 'final'
        with ThreadPoolExecutor(max_workers=4) as pool:
            result['final'] = snapshot(auth, pool)
        result['decision'] = assess(result['final']['roles'], expected, result['final']['external'])
        assert result['decision']['ready'] and result['final']['search']['status'] == 200
    except Exception as error:
        result['error_type'] = type(error).__name__
        raise
    finally:
        stopped.set(); thread.join(); save(label + '.json', result)
    print(json.dumps({'label': label, **result['decision']}))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('action', choices=['activate', 'rollback']); p.add_argument('--label', required=True)
    args = p.parse_args(); transition(args.action, args.label)
