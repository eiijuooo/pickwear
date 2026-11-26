"""Copy only requested published thumbnails from existing local MinIO to test MinIO."""
import json
from pathlib import Path
import sys
import hashlib
import pyarrow.parquet as pq
from dotenv import dotenv_values
from demo_candidate_stack import ROOT, OUT, VERSION
sys.path.insert(0, str(ROOT))
from common.object_store import ObjectStore


def walk(value):
    if isinstance(value, dict):
        if isinstance(value.get('item_id'), str): yield value['item_id']
        for child in value.values(): yield from walk(child)
    elif isinstance(value, list):
        for child in value: yield from walk(child)


def main():
    assets = {r['item_id']: r for r in pq.read_table(OUT / 'state/index' / VERSION / 'assets.snapshot.parquet').to_pylist()}
    ids = set()
    for pattern in ('browser-*/verification.json', 'edge-*/verification.json', 'missing-*/verification.json'):
        for path in OUT.glob(pattern): ids.update(walk(json.loads(path.read_text(encoding='utf-8'))))
    for arg in sys.argv[1:]:
        path = Path(arg)
        ids.update(walk(json.loads(path.read_text(encoding='utf-8'))))
    source, target = ObjectStore(), ObjectStore(dotenv_values(OUT / 'store.env'))
    result = []
    for ident in sorted(ids):
        if ident not in assets: continue
        key = assets[ident]['thumb_key']
        if target.head(key): continue
        body = source.get(key)
        target.put(key, body, 'image/webp')
        result.append({'item_id': ident, 'key': key, 'sha256': hashlib.sha256(body).hexdigest()})
    import time
    (OUT / f'additional-assets-{time.time_ns()}.json').write_text(json.dumps({'source': 'existing local MinIO read only', 'target': 'isolated MinIO', 'copied': result}, indent=2))
    print(json.dumps({'requested_ids':len(ids), 'additional_thumbnails':len(result)}))


if __name__ == '__main__': main()
