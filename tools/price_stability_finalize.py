"""Summarize recorded measurements and inspect only this isolated stack."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

import httpx
from dotenv import dotenv_values
from price_stability_stack import ROOT, OUT, NET, read, save, docker


def transitions():
    result = {}
    for label in ('forward-search', 'rollback-before-swap', 'forward-swap'):
        final = read(OUT / (label + '.json'))
        rows = [json.loads(line) for line in (OUT / (label + '-timeline.jsonl')).read_text(encoding='utf-8').splitlines()]
        result[label] = {'samples': len(rows), 'final': final['decision'],
            'not_ready': sum(not r['decision']['ready'] for r in rows),
            'external_statuses': dict(Counter(str(r['external'].get('status')) for r in rows)),
            'search_statuses': dict(Counter(str(r['search'].get('status')) for r in rows)),
            'pointer_memory_differ_samples': sum(any(v['pointer'] != v['health'].get('catalog_version') for v in r['roles'].values()) for r in rows),
            'first_expected_health_from_restart_seconds': {e['role']: (datetime.fromisoformat(e['loaded_at'])-datetime.fromisoformat(e['restart_at'])).total_seconds() for e in final['events']},
            'scope': 'bounded non-atomic polling; observed availability, not downtime percentile'}
    return result


def perf():
    folder = OUT / 'perf-v20261125-0215'
    raw = read(folder / 'latency.json')
    extra = read(folder / 'extra.json')
    concurrent = read(OUT / 'concurrent-v20261125-0215/concurrent.json')
    result = {'single': {}, 'cold_first': {k: {'ms': v['ms'], 'status': v['status']} for k,v in extra['cold_first'].items()},
              'concurrent': {k:v['summary'] for k,v in concurrent.items()}, 'effective_redis_prefix': 'stability:',
              'note': 'original metadata prefix is a dataset label; collector/seed adapter used stability:',
              'api_only': True, 'browser_latency_p95': 'not measured', 'old_catalog_improvement': 'not computed'}
    for name, value in raw['conditions'].items():
        result['single'][name] = {k:v for k,v in value.items() if k != 'samples'}
    for name in ('recommend_hit', 'save_refresh'):
        result['single'][name] = extra[name]['summary']
    stages = {}
    for name, value in concurrent.items():
        stages[name] = {}
        for stage in ('features', 'store', 'outfit', 'rec', 'search', 'swap'):
            values = [t['ms'] for row in value['samples'] for t in row.get('trace', []) if t['stage']==stage and isinstance(t.get('ms'), (int,float))]
            if values:
                import numpy as np
                stages[name][stage] = {'n':len(values), 'p50':float(np.percentile(values,50)), 'p95':float(np.percentile(values,95)), 'max':max(values)}
    result['concurrent_existing_trace_ms'] = stages
    result['redis_wait_vs_io'] = 'existing trace aggregates state access; queue wait and socket I/O not independently timed this run'
    return result


def runtime():
    production = ROOT / 'tmp/railway-functional-price-release-20261125'
    expected = read(production / 'checked-api-gateway.json')['runtime']['files']
    package_expected = read(production / 'new-python-runtime.json')['runtime']
    code = "import json,sys,hashlib;from pathlib import Path;from importlib.metadata import distributions;print(json.dumps({'python':sys.version,'packages':{d.metadata['Name'].lower():d.version for d in distributions()},'files':{n:hashlib.sha256((Path('/app')/n).read_bytes()).hexdigest() for n in " + repr(list(expected)) + "}}))"
    stack = read(OUT / 'stack.json')
    stack.update(read(OUT / 'cache-stack.json'))
    result = {}
    for role in ('rec-models', 'search-engine', 'api-gateway'):
        observed = json.loads(docker('exec', stack[role]['name'], 'python', '-c', code))
        differences = {k:[package_expected['packages'].get(k),v] for k,v in observed['packages'].items() if package_expected['packages'].get(k)!=v}
        result[role] = {'source_files': len(expected), 'source_match': expected == observed['files'], 'runtime': observed,
                        'package_differences': differences, 'python_matches': package_expected['python'] == observed['python']}
        assert result[role]['source_match']
    config = dotenv_values(OUT / 'runtime.env')
    with httpx.Client(base_url='http://127.0.0.1:19980',auth=('viewer',config['SITE_PASSWORD']),trust_env=False,timeout=20) as client:
        html = client.get('/').text
        assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
        result['frontend'] = {'assets': {a:hashlib.sha256(client.get(a).content).hexdigest() for a in assets}}
    # Read-only test-only admin counters. No production credentials involved.
    with httpx.Client(base_url='http://127.0.0.1:19900',trust_env=False,timeout=20) as client:
        stats = client.get('/api/admin/stats',headers={'X-Admin-Token':config['ADMIN_TOKEN']}).json()
    result['isolated_ai'] = {k:stats.get(k) for k in ('ai_calls','ai_usage','ai_cache_hits','catalog_version')}
    assert all(v == 0 for v in result['isolated_ai']['ai_calls'].values())
    info = docker('exec', NET+'-redis', 'redis-cli', '--raw', 'INFO', 'server')
    result['redis_version'] = next(l.split(':',1)[1] for l in info.splitlines() if l.startswith('redis_version:'))
    return result


if __name__ == '__main__':
    result = {'transitions':transitions(),'performance':perf(),'runtime':runtime()}
    save('summary.json',result)
    print(json.dumps({'transitions':result['transitions'],'runtime':{k:{n:v[n] for n in ('source_match','python_matches','package_differences')} for k,v in result['runtime'].items() if 'source_match' in v}},ensure_ascii=False))
