"""Summarize isolated HTTP evidence and test-only Redis ledger; never call production."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

import redis

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'tmp/search-guidance-integration-20261124'
PREFIX = 'guidance-integration:'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def requests(value, out):
    if isinstance(value, dict):
        if 'request_id' in value and 'ai' in value:
            ai = value.get('ai') or {}
            out.append({'request_id': value['request_id'],
                        'provider_calls': ai.get('provider_calls'), 'count_source': ai.get('count_source')})
        for child in value.values():
            requests(child, out)
    elif isinstance(value, list):
        for child in value:
            requests(child, out)


def main():
    baseline = read(BASE / 'baseline.json')
    result = {'baseline_head': baseline['head'], 'branch': subprocess.check_output(
        ['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip(),
        'head_at_audit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'scope': 'isolated localhost HTTP, cached AI vectors, real test Redis; no production requests'}
    result['preserved'] = {file: {'sha256': digest(ROOT / file), 'matches_start': digest(ROOT / file) == old}
                           for file, old in baseline['preserved'].items()}
    result['tags_unchanged'] = subprocess.check_output(['git', 'show-ref', '--tags'], cwd=ROOT, text=True) == baseline['tags']
    raw = ROOT / 'tmp/railway-20261123/demo-final/text/verification.json'
    result['request_id_correction'] = {'correct': baseline['raw_text_request_ids'], 'raw_file': str(raw.relative_to(ROOT)),
        'sha256': digest(raw), 'raw_unchanged': digest(raw) == baseline['raw_text_sha256']}
    result['browser_runs'] = []
    observed = []
    for file in sorted(BASE.glob('*browser-*/verification.json')):
        data = read(file)
        requests(data, observed)
        result['browser_runs'].append({'file': str(file.relative_to(ROOT)), 'sha256': digest(file),
            'passed': data.get('passed', False), 'failure': data.get('failure'), 'browser': data.get('browser'),
            'checks': data.get('checks'), 'bundles': data.get('bundles'),
            'measurements': {k: v for k, v in data.items() if k in ('mobile-before', 'mobile-after', 'mobile', 'desktop')}})
    # Duplicate trace envelopes are retained in raw files; count each request once.
    unique = {item['request_id']: item for item in observed}
    result['response_accounting'] = {'requests': len(unique),
        'reported_zero': sum(x['provider_calls'] == 0 for x in unique.values()),
        'reported_nonzero': [x for x in unique.values() if x['provider_calls'] not in (None, 0)],
        'unavailable': [x for x in unique.values() if x['provider_calls'] is None]}
    client = redis.Redis(host='127.0.0.1', port=16389, decode_responses=True)
    assert client.ping()
    ledger = {}
    for pattern in ('*ai:request:*:calls', '*ai:daily:*', '*ai:run:*', '*metrics:ai_calls:*'):
        for key in client.scan_iter(match=PREFIX + pattern):
            ledger[key] = int(client.get(key) or 0)
    result['test_redis'] = {'endpoint': '127.0.0.1:16389', 'prefix': PREFIX,
        'version': client.info()['redis_version'], 'provider_ledger': ledger,
        'all_provider_counters_zero': all(value == 0 for value in ledger.values()),
        'queried_request_counters': {key: int(client.get(PREFIX + f'ai:request:{key}:calls') or 0) for key in unique},
        'cache_ttls': {kind: client.ttl(value['key']) for kind, value in read(BASE / 'test-cache.json').items()}}
    logs = []
    for file in BASE.glob('*.jsonl'):
        for line in file.read_text(encoding='utf-8').splitlines():
            if line.strip():
                logs.append(read_line(line, file.name))
    result['provider_guards'] = {'attempts_to_enter_provider': sum(bool(x.get('provider_boundary_called')) for x in logs),
        'blocked_network': [x for x in logs if 'blocked_network' in x],
        'injected_faults': [x for x in logs if 'injected_photo_fault' in x]}
    result['unit_test_runs'] = []
    for name in ('regression-before.json', 'frontend-final.json', 'frontend-last.json'):
        data = read(BASE / name)
        result['unit_test_runs'].append({'file': str((BASE / name).relative_to(ROOT)), 'sha256': digest(BASE / name),
            'total': data['numTotalTests'], 'passed': data['numPassedTests'], 'failed': data['numFailedTests']})
    index = BASE / 'dist/index.html'
    assets = ['index.html'] + re.findall(r'(?:src|href)="/(assets/[^"?#]+\.(?:js|css))"', index.read_text())
    result['final_bundle'] = {name: digest(BASE / 'dist' / name) for name in assets}
    result['actual_provider_calls'] = 0 if (result['provider_guards']['attempts_to_enter_provider'] == 0
        and result['test_redis']['all_provider_counters_zero'] and not result['response_accounting']['reported_nonzero']) else 'audit_required'
    target = BASE / 'final-audit.json'
    if target.exists():
        raise SystemExit('Final audit already exists; preserve it and select a new output file.')
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'file': str(target), 'provider_calls': result['actual_provider_calls'],
        'response_counts': {k: v if isinstance(v, int) else len(v) for k, v in result['response_accounting'].items()},
        'preserved': all(v['matches_start'] for v in result['preserved'].values()),
        'tags_unchanged': result['tags_unchanged']}, ensure_ascii=False))


def read_line(line, filename):
    return {**json.loads(line), 'log': filename}


if __name__ == '__main__':
    main()
