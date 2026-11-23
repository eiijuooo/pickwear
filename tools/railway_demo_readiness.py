"""Read-only demo preflight. No search, recommendation, writes or AI invocation.

Creates a unique local evidence folder; never changes limits or resets ledgers.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import httpx
from dotenv import dotenv_values

from railway_control import cli, PROJECT, WORKSPACE
from railway_demo_prepare import remote, service_rows, STATS

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
CUSTOMER = 'https://frontend-production-4a46f225.up.railway.app'
ADMIN = 'https://dashboard-production-c9bab703.up.railway.app'
REQUEST_SECONDS = 20
EXPECTED_CAPTURES = 13
EXPECTED_FILES = EXPECTED_CAPTURES + 1
CATALOG = 'v20261119-2200'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def materials():
    folder = ROOT / 'output/railway-demo-20261204'
    manifest = read(folder / 'manifest.json')
    rows = []
    for entry in manifest:
        path = (folder / entry['file']).resolve()
        assert path.parent == folder.resolve(), 'manifest must contain direct files'
        exists = path.is_file()
        rows.append({'file': entry['file'], 'exists': exists,
                     'expected_sha256': entry['sha256'],
                     'actual_sha256': sha(path) if exists else None,
                     'match': exists and sha(path) == entry['sha256']})
    expected = {entry['file'] for entry in manifest}
    actual = {p.name for p in folder.glob('*.png')}
    completion = read(ROOT / 'tmp/railway-20261123/demo-final/completion.json')
    baseline = {name: (ROOT / name).is_file() and sha(ROOT / name) == value
                for name, value in completion['artifacts'].items()}
    return {'manifest_sha256': sha(folder / 'manifest.json'), 'files': rows,
            'expected_count': EXPECTED_FILES, 'actual_png_count': len(actual),
            'missing_png': sorted(expected - actual), 'unexpected_png': sorted(actual - expected),
            'baseline_completion_artifact_matches': baseline,
            'pass': len(rows) == EXPECTED_FILES and all(r['match'] for r in rows)
                    and expected == actual}


def http_checks():
    private = ROOT / 'data/runtime/railway-20261123'
    customer_password = dotenv_values(private / 'demo-access.env', interpolate=False)['DEMO_PASSWORD']
    admin_password = dotenv_values(private / 'dashboard-access.env', interpolate=False)['DASHBOARD_SITE_PASSWORD']
    customer_auth = httpx.BasicAuth('viewer', customer_password)
    admin_auth = httpx.BasicAuth('operator', admin_password)
    cases = [
        ('customer_guest', CUSTOMER, '/', None, 401),
        ('customer_authenticated', CUSTOMER, '/', customer_auth, 200),
        ('customer_health', CUSTOMER, '/health', customer_auth, 200),
        ('customer_admin_block', CUSTOMER, '/api/admin/stats', customer_auth, 404),
        ('admin_guest', ADMIN, '/', None, 401),
        ('admin_authenticated', ADMIN, '/', admin_auth, 200),
        ('admin_reject_customer_identity', ADMIN, '/', customer_auth, 401),
        ('admin_minimal_health', ADMIN, '/_stcore/health', None, 200),
    ]
    rows = []
    with httpx.Client(timeout=REQUEST_SECONDS, follow_redirects=False, trust_env=False) as client:
        for name, origin, path, auth, expected in cases:
            row = {'name': name, 'url': origin + path, 'expected': expected, 'method': 'GET'}
            try:
                response = client.get(origin + path, auth=auth)
                row.update(status=response.status_code, bytes=len(response.content),
                           body_sha256=hashlib.sha256(response.content).hexdigest(),
                           pass_status=response.status_code == expected)
                if name == 'customer_health' and response.status_code == 200:
                    data = response.json()
                    row['health'] = {k: data.get(k) for k in ('status', 'catalog_version', 'ai_configuration')}
                    row['catalog_matches'] = data.get('catalog_version') == CATALOG
            except (httpx.HTTPError, ValueError) as error:
                row.update(error_type=type(error).__name__, pass_status=False)
            rows.append(row)
    return {'scope': 'Actual HTTPS GET/auth/health only; no browser JS or application actions',
            'rows': rows, 'pass': all(r['pass_status'] and r.get('catalog_matches', True) for r in rows)}


def photo_cache(instance):
    previous = read(ROOT / 'tmp/railway-20261123/demo-final/final.json')
    key = previous['caches']['cache']['photo_embedding']['key']
    code = '''
import json,time
from common.redis_state import RedisState
from common.ai_gateway import public_configuration
state=RedisState()
key=PHOTO_KEY
value=state.get(key)
ttl=state.run(lambda p:p.ttl(state.key(key)))[0]
print(json.dumps({'observed_epoch':time.time(),'key':key,'present':value is not None,
 'dimension':len(value) if isinstance(value,list) else None,'ttl_seconds':ttl,
 'configuration':public_configuration(),'provider_invoked':False}))
'''.replace('PHOTO_KEY', repr(key))
    return remote(instance, code)


def usage():
    data = json.loads(cli(['usage', 'projects', '--workspace', WORKSPACE, '--json']))
    data['projects'] = [p for p in data['projects'] if p['id'] == PROJECT]
    return data


def main():
    now = datetime.now(KST)
    output = ROOT / 'tmp/railway-20261123' / ('readiness-' + now.strftime('%Y%m%d-%H%M%S'))
    output.mkdir(exist_ok=False)
    evidence = {'observed_at_kst': now.isoformat(), 'scope': 'Read-only preflight; future rehearsal not executed',
                'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'materials': materials()}
    try:
        rows, volumes = service_rows()
        evidence.update(services=rows, volumes=volumes)
        instance = rows['api-gateway']['instance']
        evidence['ledger_before'] = remote(instance, STATS)
        with ThreadPoolExecutor(max_workers=3) as pool:
            a = pool.submit(http_checks)
            b = pool.submit(photo_cache, rows['search-engine']['instance'])
            c = pool.submit(usage)
            evidence.update(http=a.result(), photo_cache=b.result(), usage=c.result())
        evidence['ledger_after'] = remote(instance, STATS)
        evidence['provider_counter_delta'] = {
            point: evidence['ledger_after']['ai_calls'][point] - evidence['ledger_before']['ai_calls'][point]
            for point in ('A3', 'A4', 'A5')}
        old = read(ROOT / 'tmp/railway-20261123/demo-final/final.json')
        evidence['same_deployments_and_images'] = all(
            (row['deployment'], row['image']) == (old['services'][role]['deployment'], old['services'][role]['image'])
            for role, row in rows.items())
        evidence['same_volume_ids_and_mounts'] = sorted(volumes, key=lambda v: v['id']) == sorted(old['volumes'], key=lambda v: v['id'])
        evidence['checks_pass'] = (evidence['http']['pass'] and evidence['materials']['pass']
                                  and not any(evidence['provider_counter_delta'].values())
                                  and all(r['status'] == 'SUCCESS' for r in rows.values()))
    except Exception as error:
        evidence.update(error_type=type(error).__name__, checks_pass=False)
        # Raw exception details can contain third-party credential diagnostics.
    (output / 'readiness.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'evidence': str(output / 'readiness.json'), 'pass': evidence.get('checks_pass'),
                      'provider_delta': evidence.get('provider_counter_delta'), 'error_type': evidence.get('error_type')}))
    if not evidence.get('checks_pass'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
