"""Read-only external HTTPS asset/data checks, with no credential output."""
import hashlib
import io
import json
from pathlib import Path
import re
from datetime import datetime, timezone
import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://frontend-production-4a46f225.up.railway.app'
EVIDENCE = ROOT / 'tmp/railway-20261123'
ITEMS = {'top': '5287968', 'bottom': '1327522', 'outer': '5991805'}


def main():
    values = dict(line.split('=', 1) for line in
                  (ROOT / 'data/runtime/railway-20261123/.env').read_text().splitlines() if '=' in line)
    manifest = json.loads((EVIDENCE / 'source-manifest.json').read_text(encoding='utf-8'))
    objects = {r['key']: r for r in manifest['objects']}
    report = {'at': datetime.now(timezone.utc).isoformat(), 'origin': BASE, 'images': [], 'assets': []}
    with httpx.Client(auth=('viewer', values['SITE_PASSWORD']), timeout=20, trust_env=False) as client:
        health = client.get(BASE + '/health'); health.raise_for_status()
        report['health'] = health.json()
        assert report['health']['status'] == 'ok'
        assert report['health']['ai_configuration']['ai_disabled'] is True
        for slot, item in ITEMS.items():
            for size, prefix in (('original', 'images/original/'), ('thumb', 'images/thumb/')):
                key = next(k for k in objects if k.startswith(prefix + item + '.'))
                response = client.get(f'{BASE}/api/images/{item}', params={'size': size})
                response.raise_for_status()
                digest = hashlib.sha256(response.content).hexdigest()
                image = Image.open(io.BytesIO(response.content)); dimensions = image.size; image.verify()
                record = {'slot': slot, 'item_id': item, 'size': size, 'http': response.status_code,
                          'content_type': response.headers.get('content-type'), 'bytes': len(response.content),
                          'sha256': digest, 'manifest_sha_equal': digest == objects[key]['sha256'],
                          'dimensions': dimensions, 'decoded': True,
                          'catalog_version': response.headers.get('x-catalog-version')}
                report['images'].append(record)
                assert record['manifest_sha_equal'] and record['catalog_version'] == 'v20261119-2200'
        html = client.get(BASE + '/'); html.raise_for_status()
        paths = ['/', *re.findall(r'(?:src|href)="(/assets/[^" ]+\.(?:js|css))"', html.text)]
        for url in paths:
            response = html if url == '/' else client.get(BASE + url)
            response.raise_for_status()
            report['assets'].append({'path': url, 'bytes': len(response.content),
                                     'sha256': hashlib.sha256(response.content).hexdigest()})
            for secret in values.values():
                assert secret.encode() not in response.content, 'private value found in public assets'
            if url.endswith('.js'):
                report['bundle_private_dns'] = b'railway.internal' in response.content
                report['bundle_localhost_url'] = bool(re.search(rb'https?://(?:localhost|127\.0\.0\.1|192\.168\.)', response.content))
                assert not report['bundle_private_dns'] and not report['bundle_localhost_url']
        report['spa_refresh_status'] = client.get(BASE + '/presentation-route').status_code
        assert report['spa_refresh_status'] == 200
    report['pass'] = True
    destination = EVIDENCE / ('http-check-' + datetime.now().strftime('%H%M%S') + '.json')
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'evidence': str(destination), 'pass': True, 'images': len(report['images'])}))


if __name__ == '__main__':
    main()
