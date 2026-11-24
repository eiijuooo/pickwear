"""Read-only demo preflight. No search, recommendation, writes or AI invocation.

Creates a unique local evidence folder; never changes limits or resets ledgers.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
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
CATALOG = 'v20261125-0215'
UPDATED_ROLES = ('rec-models', 'search-engine', 'api-gateway', 'frontend')
RELEASE_REPORT = 'docs/RAILWAY_FUNCTIONAL_PRICE_RELEASE_20261125.json'
ORIGINAL_STATE = 'tmp/railway-20261123/demo-final/final.json'
CATALOG_PORTS = {'rec-models': 8003, 'search-engine': 8002, 'api-gateway': 8000}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def merge_baseline(original, release):
    """Update only the four approved roles; never learn an expectation from live state."""
    expected = deepcopy(original)
    replacements = release['release_audit']['role_ids']
    assert set(replacements) == set(UPDATED_ROLES), 'unexpected release role set'
    for role in UPDATED_ROLES:
        current = replacements[role]['current']
        assert current['service'] == original['services'][role]['service'], 'another service'
        assert current['status'] == 'SUCCESS' and current['image'], 'unverified release'
        expected['services'][role].update(deployment=current['deployment'], image=current['image'])
    return expected


def compare_baseline(rows, volumes, expected):
    roles = sorted(set(rows) | set(expected['services']))
    comparisons = {}
    for role in roles:
        actual, before = rows.get(role, {}), expected['services'].get(role, {})
        comparisons[role] = {
            'expected_deployment': before.get('deployment'), 'actual_deployment': actual.get('deployment'),
            'expected_image': before.get('image'), 'actual_image': actual.get('image'),
            'match': bool(actual and before) and all(actual.get(k) == before.get(k)
                for k in ('service', 'deployment', 'image'))}
    return {'deployment_comparisons': comparisons,
            'same_deployments_and_images': all(r['match'] for r in comparisons.values()),
            'same_volume_ids_and_mounts': sorted(volumes, key=lambda v: v['id']) ==
                sorted(expected['volumes'], key=lambda v: v['id'])}


def checks_pass(evidence):
    return (evidence['http']['pass'] and evidence['materials']['pass']
            and not any(evidence['provider_counter_delta'].values())
            and evidence['same_deployments_and_images'] and evidence['same_volume_ids_and_mounts']
            and evidence['shared_ai_state_matches']
            and evidence['catalog_states_match']
            and all(r['status'] == 'SUCCESS' for r in evidence['services'].values()))


def compare_catalogs(states, version, manifest_sha):
    return set(states) == set(CATALOG_PORTS) and all(
        r['status'] == 200 and r['loaded'] == r['pointer'] == version
        and r['manifest_sha256'] == manifest_sha for r in states.values())


def catalog_states(rows):
    """Read each actual role, not only gateway's outward catalog label."""
    results = {}
    for role, port in CATALOG_PORTS.items():
        code = '''import json,os,hashlib,urllib.request
from pathlib import Path
d=Path(os.environ['DATA_DIR']);v=(d/'index/current').read_text().strip()
with urllib.request.urlopen('http://127.0.0.1:PORT/health',timeout=10) as response:
 body=json.load(response);status=response.status
print(json.dumps({'status':status,'loaded':body['catalog_version'],'pointer':v,
 'manifest_sha256':hashlib.sha256((d/'index'/v/'manifest.json').read_bytes()).hexdigest()}))
'''.replace('PORT', str(port))
        results[role] = remote(rows[role]['instance'], code)
    return results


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
    previous = read(ROOT / ORIGINAL_STATE)
    key = previous['caches']['cache']['photo_embedding']['key']
    code = '''
import hashlib,json,os,time
from datetime import datetime,timezone
from common.redis_state import RedisState
from common.ai_gateway import public_configuration
state=RedisState()
key=PHOTO_KEY
value=state.get(key)
ttl=state.run(lambda p:p.ttl(state.key(key)))[0]
config=public_configuration();policy=config['usage_policy']
day=datetime.now(timezone.utc).strftime('%Y%m%d')
keys=['ai:run:'+str(policy['run_id'])+':generation',
      'ai:run:'+str(policy['run_id'])+':embedding','ai:daily:'+day]
raw=state.run(lambda p:p.mget([state.key(k) for k in keys]))[0]
used=[int(v) if v is not None else None for v in raw]
daily_remaining=max(0,int(policy['daily_limit'])-int(used[2] or 0))
usage={'observed_keys':dict(zip(keys,used)),'daily_remaining':daily_remaining,
 'absence_policy':'missing counters remain null; reservation policy treats never-created values as zero'}
for index,kind in enumerate(('generation','embedding')):
 limit=int(policy[kind+'_limit']);remaining=max(0,limit-int(used[index] or 0))
 usage[kind]={'used':used[index],'limit':limit,'run_remaining':remaining,
              'effective_remaining':min(remaining,daily_remaining)}
print(json.dumps({'observed_epoch':time.time(),'key':key,'present':value is not None,
 'dimension':len(value) if isinstance(value,list) else None,'ttl_seconds':ttl,
 'configuration':config,'usage':usage,'provider_invoked':False,
 'storage_fingerprint':hashlib.sha256(json.dumps([os.environ.get('REDIS_URL',''),state.prefix]).encode()).hexdigest()}))
'''.replace('PHOTO_KEY', repr(key))
    return remote(instance, code)


def usage():
    data = json.loads(cli(['usage', 'projects', '--workspace', WORKSPACE, '--json']))
    data['projects'] = [p for p in data['projects'] if p['id'] == PROJECT]
    return data


def main(reuse_material_evidence=False):
    now = datetime.now(KST)
    output = ROOT / 'tmp/railway-20261123' / ('readiness-' + now.strftime('%Y%m%d-%H%M%S'))
    output.mkdir(exist_ok=False)
    if reuse_material_evidence:
        source = 'docs/RAILWAY_DEMO_READINESS_20261124.json'
        material_result = {**read(ROOT / source)['materials'],
            'scope': 'Reused historical file verification; image bytes not rehashed this run', 'source': source}
    else:
        material_result = {**materials(), 'scope': 'Files read and hashed in this run'}
    evidence = {'observed_at_kst': now.isoformat(), 'scope': 'Read-only preflight; future rehearsal not executed',
                'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'materials': material_result}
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
        gateway_state = photo_cache(rows['api-gateway']['instance'])
        evidence['ai_service_state'] = {'api-gateway': gateway_state, 'search-engine': evidence['photo_cache']}
        evidence['shared_ai_state_matches'] = all(gateway_state[k] == evidence['photo_cache'][k]
            for k in ('storage_fingerprint', 'configuration', 'usage'))
        release = read(ROOT / RELEASE_REPORT)
        assert CATALOG == release['catalog_version'], 'release catalog expectation mismatch'
        evidence['catalog_states'] = catalog_states(rows)
        evidence['catalog_states_match'] = compare_catalogs(evidence['catalog_states'],
            release['catalog_version'], release['published_manifest_sha256'])
        expected = merge_baseline(read(ROOT / ORIGINAL_STATE), release)
        evidence['baseline'] = {'original': ORIGINAL_STATE, 'release': RELEASE_REPORT,
                                'app_sha': release['app_sha'], 'updated_roles': list(UPDATED_ROLES)}
        evidence.update(compare_baseline(rows, volumes, expected))
        evidence['checks_pass'] = checks_pass(evidence)
    except Exception as error:
        evidence.update(error_type=type(error).__name__, checks_pass=False)
        # Raw exception details can contain third-party credential diagnostics.
    (output / 'readiness.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'evidence': str(output / 'readiness.json'), 'pass': evidence.get('checks_pass'),
                      'provider_delta': evidence.get('provider_counter_delta'), 'error_type': evidence.get('error_type')}))
    if not evidence.get('checks_pass'):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse-material-evidence', action='store_true',
        help='Reuse the completed 11/24 photo/capture file check; still read current deployment and AI state')
    main(parser.parse_args().reuse_material_evidence)
