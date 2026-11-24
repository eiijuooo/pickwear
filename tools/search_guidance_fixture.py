"""Prepare isolated UI replay from recorded Railway responses; no API execution.

Optional --assets reads only deployed HTML/JS/CSS and product thumbnails, never
searches, saves preferences, emits events, or calls an AI provider.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'tmp/railway-20261123/demo-final'
OUT = ROOT / 'tmp/v1-search-guidance-20261124'
ORIGIN = 'https://frontend-production-4a46f225.up.railway.app'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {}
    records = {}
    for phase in ('text', 'combined', 'personal-outfit', 'onboarding-followthrough'):
        path = BASE / phase / 'verification.json'
        sources[str(path.relative_to(ROOT))] = sha(path.read_bytes())
        records[phase] = read(path)
    personal = records['personal-outfit']
    all_responses = [r for v in records.values() for r in v['responses']]

    def first(prefix):
        return next(r['body'] for r in all_responses if r['path'].startswith(prefix))

    fixture = {
        'scope': 'Recorded real API responses; in-memory storage replay, not new backend E2E',
        'sources': sources,
        'personas': first('/api/personas'),
        'recommend': first('/api/recommend'),
        'features': first('/api/features/'),
        'select': first('/api/onboarding/select'),
        'photo': next(
            r['body'] for r in personal['responses'] if r['path'] == '/api/personalized-search'),
        'text': next(r['body'] for r in records['text']['responses'] if r['path'] == '/api/personalized-search'),
        'combined': next(r['body'] for r in records['combined']['responses'] if r['path'] == '/api/personalized-search'),
        'profiles': {r['key']: r['response'] for r in personal['profiles']},
        'outfit': first('/api/budget-set'),
        'swap': first('/api/outfit/swap'),
    }
    # Presentation test state only. Product lists and score values stay verbatim.
    fixture['features']['features']['persona_scores'] = fixture['personas']['default_scores']
    fixture['features']['features']['preferences'] = {'target_audience': 'men', 'preferred_fit': 'regular'}
    fixture['features']['persona_source'] = 'stored'
    (OUT / 'fixtures.json').write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
    if not (OUT / 'before-dist').exists():
        shutil.copytree(ROOT / 'frontend/dist', OUT / 'before-dist')
    return fixture


def assets(fixture, additional=False):
    import httpx
    from dotenv import dotenv_values
    password = dotenv_values(ROOT / 'data/runtime/railway-20261123/demo-access.env', interpolate=False)['DEMO_PASSWORD']
    asset_dir = OUT / 'assets'
    asset_dir.mkdir(exist_ok=True)
    audit = {'scope': 'Read-only static assets and thumbnails; no search or events', 'requests': []}
    with httpx.Client(auth=('viewer', password), timeout=20, trust_env=False, follow_redirects=False) as client:
        def get(path):
            response = client.get(ORIGIN + path)
            response.raise_for_status()
            audit['requests'].append({'path': path, 'status': response.status_code, 'sha256': sha(response.content)})
            return response.content
        if not additional:
            html = get('/')
            paths = ['/index.html'] + re.findall(r'(?:src|href)="(/assets/[^"?#]+\.(?:js|css))"', html.decode())
            audit['bundle_matches_preserved_dist'] = True
            for path in paths:
                data = html if path == '/index.html' else get(path)
                local = OUT / 'before-dist' / path.lstrip('/')
                equal = local.is_file() and local.read_bytes() == data
                audit['bundle_matches_preserved_dist'] &= equal
            assert audit['bundle_matches_preserved_dist'], 'Baseline bundle differs; do not silently replace it'
        ids = set()
        def collect(value):
            if isinstance(value, dict):
                if 'item_id' in value and 'price' in value:
                    ids.add(str(value['item_id']))
                for child in value.values(): collect(child)
            elif isinstance(value, list):
                for child in value: collect(child)
        collect(fixture)
        for item_id in sorted(ids):
            assert item_id.isdigit(), 'Only recorded product IDs are allowed here'
            target = asset_dir / (item_id + '.image')
            if not target.exists(): target.write_bytes(get('/api/images/' + item_id + '?size=thumb'))
    (OUT / ('additional-static-read.json' if additional else 'static-read.json')).write_text(json.dumps(audit, indent=2), encoding='utf-8')
    print(json.dumps({'static_bundle_match': audit.get('bundle_matches_preserved_dist'), 'images': len(ids), 'AI_calls': 0}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--assets', action='store_true')
    parser.add_argument('--additional-assets', action='store_true')
    args = parser.parse_args()
    fixture = read(OUT/'fixtures-after.json') if args.additional_assets else prepare()
    if args.additional_assets: assets(fixture, additional=True)
    elif args.assets: assets(fixture)
    else: print('Prepared recorded-response fixtures and preserved bundle')
