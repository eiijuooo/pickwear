"""Inspect every published input row and preserve exact exclusion evidence."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from common.catalog_eligibility import POLICY_VERSION, classify
from common.style_artifact import digest

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'tmp/v1-demo-candidate-20261126/state/index/v20261125-0215'
OUT = ROOT / 'output/catalog-cleanup-20261203'
NEW_VERSION = 'v20261203-1600'
SNAPSHOT_FIELDS = ('items.parquet', 'assets.snapshot.parquet', 'item_persona_scores.parquet',
                   'item_embeddings.npy', 'item_ids.json', 'faiss.index', 'manifest.json')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def main():
    table = pq.read_table(BASE / 'items.parquet')
    rows = table.to_pylist()
    assets = {r['item_id']: r for r in pq.read_table(BASE / 'assets.snapshot.parquet').to_pylist()}
    manifest = read(BASE / 'manifest.json')
    assert len({r['item_id'] for r in rows}) == len(rows)
    records = []
    for item in rows:
        source = json.loads(json.dumps(item, default=lambda v: v.isoformat()))
        asset = assets.get(item['item_id'], {})
        decision = classify(item)
        records.append({'item_id': item['item_id'], 'decision': decision,
            'source_row_sha256': digest(source), 'source_row': source,
            'image': {k: asset.get(k) for k in ('sha256', 'source_url', 'object_key', 'status', 'width', 'height')},
            'description_evidence': 'not_available_in_published_or_raw_schema',
            'human_review': 'not_requested_for_every_item', 'visual_review': 'not_yet_observed'})
    counts = dict(Counter(r['decision']['status'] for r in records))
    assert sum(counts.values()) == len(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'decisions.jsonl').open('w', encoding='utf8') as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    for state in ('excluded', 'review'):
        ids = {r['item_id'] for r in records if r['decision']['status'] == state}
        selected = [r for r in rows if r['item_id'] in ids]
        pq.write_table(pa.Table.from_pylist(selected, schema=table.schema), OUT / f'{state}-originals.parquet')
    summary = {'schema': 'catalog-eligibility-audit-v1', 'at': datetime.now(timezone.utc).isoformat(),
        'source_catalog': manifest['catalog_version'], 'candidate_catalog': NEW_VERSION,
        'source_sha256': {name: sha(BASE / name) for name in SNAPSHOT_FIELDS},
        'policy_version': POLICY_VERSION, 'policy_source_sha256': sha(ROOT / 'common/catalog_eligibility.py'),
        'original_count': len(rows), 'previous_service_count': manifest['summary']['service']['rows'],
        'counts': counts, 'reasons': dict(Counter(r['decision']['reason'] for r in records)),
        'new_blocked_service_count': sum(r['source_row']['curation_status'] != 'rejected' and r['decision']['status'] != 'eligible' for r in records),
        'decision_sha256': sha(OUT / 'decisions.jsonl'), 'provider_calls': 0,
        'images': 'existing inventory metadata for every row; actual visual observations recorded separately',
        'original_db': 'read-only; not modified', 'published': False}
    save(OUT / 'audit-summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf8')
    main()
