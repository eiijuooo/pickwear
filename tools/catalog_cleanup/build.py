"""Build a new isolated index from existing vectors; never publish or touch live state."""
import copy
import json
import shutil
from collections import Counter

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from common.catalog_admission import row_hash
from common.catalog_eligibility import POLICY_VERSION
from common.style_artifact import digest
from data_pipeline.s7_index import build_index
from data_pipeline.s8_publish import validate_artifacts
from rec_models.catalog import CENTROID_LIMIT
from .audit import ROOT, BASE, OUT, NEW_VERSION, read, save, sha

DATA = OUT / 'isolated-data'
RELEASE = ROOT / 'output/railway-quality-release-20261201/release-data'


def counts(rows):
    return {'rows': len(rows), 'has_image': sum(r['has_image'] for r in rows),
            'has_embedding': sum(r['has_embedding'] for r in rows), 'bundles': sum(r['is_bundle'] for r in rows),
            'curation_status': dict(Counter(r['curation_status'] for r in rows))}


def main():
    audit = read(OUT / 'audit-summary.json')
    if sha(ROOT / 'common/catalog_eligibility.py') != audit['policy_source_sha256']:
        raise ValueError('eligibility_policy_changed_since_audit')
    if any(sha(BASE / name) != value for name, value in audit['source_sha256'].items()):
        raise ValueError('source_changed_since_audit')
    if sha(OUT / 'decisions.jsonl') != audit['decision_sha256']:
        raise ValueError('decisions_changed')
    records = {r['item_id']: r for r in map(json.loads, (OUT / 'decisions.jsonl').read_text(encoding='utf8').splitlines())}
    original = pq.read_table(BASE / 'items.parquet')
    allowed = {k for k, r in records.items() if r['decision']['status'] == 'eligible'}
    selected = []
    for item in original.to_pylist():
        if item['item_id'] not in allowed:
            continue
        if records[item['item_id']]['decision']['reason'] == 'bundle_substring_false_positive':
            item['is_bundle'] = False
            item['curation_reasons'] = [r for r in item['curation_reasons'] if r != 'bundle']
            if not item['curation_reasons']:
                item['curation_status'] = 'approved'
        selected.append(item)
    dest = DATA / 'index' / NEW_VERSION
    dest.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(selected, schema=original.schema), dest / 'items.parquet')
    for name in ('assets.snapshot.parquet', 'item_persona_scores.parquet'):
        table = pq.read_table(BASE / name)
        pq.write_table(pa.Table.from_pylist([r for r in table.to_pylist() if r['item_id'] in allowed], schema=table.schema), dest / name)
    assets_table = pq.read_table(BASE / 'assets.snapshot.parquet')
    pq.write_table(pa.Table.from_pylist([r for r in assets_table.to_pylist() if r['item_id'] not in allowed],
                                      schema=assets_table.schema), OUT / 'archived-assets.parquet')
    for name in ('persona_registry.json', 'collection_source.json'):
        shutil.copyfile(BASE / name, dest / name)
    ids = read(BASE / 'item_ids.json')
    vectors = np.load(BASE / 'item_embeddings.npy', allow_pickle=False)
    index = build_index(selected, ids, vectors, dest)
    new_ids = read(dest / 'item_ids.json')
    new_vectors = np.load(dest / 'item_embeddings.npy', allow_pickle=False)
    positions = {key: n for n, key in enumerate(new_ids)}
    scores = {r['item_id']: r for r in pq.read_table(dest / 'item_persona_scores.parquet').to_pylist()}
    personas = [p['key'] for p in read(dest / 'persona_registry.json')['personas']]
    representatives = {p: sorted(new_ids, key=lambda k: (-scores[k][p], k))[:CENTROID_LIMIT] for p in personas}
    np.save(dest / 'persona_centroids.npy', np.stack([new_vectors[[positions[k] for k in representatives[p]]].mean(axis=0) for p in personas]))
    save(dest / 'persona_representatives.json', representatives)
    source_labels = read(RELEASE / 'style-label-release.json')
    eligibility = {'policy_version': POLICY_VERSION, 'catalog_version': NEW_VERSION,
        'source_catalog': BASE.name, 'source_manifest_sha256': audit['source_sha256']['manifest.json'],
        'original_count': len(records), 'decision_sha256': audit['decision_sha256'],
        'eligible': {r['item_id']: {'source_row_sha256': records[r['item_id']]['source_row_sha256'],
                      'current_row_sha256': row_hash(r)} for r in selected},
        'blocked': {k: {**r['decision'], 'item_id': k, 'name': r['source_row']['name']}
                    for k, r in records.items() if k not in allowed},
        'inherited_labels': {k: {'label_sha256': digest(label), 'source_image_url': records[k]['source_row']['source_image_url']}
                             for k, label in source_labels['items'].items() if k in allowed}}
    save(dest / 'eligibility.json', eligibility)
    assets = {r['item_id']: r for r in pq.read_table(dest / 'assets.snapshot.parquet').to_pylist()}
    consistency = validate_artifacts(dest, selected, assets, None, audit['previous_service_count'])
    consistency.update(scope='isolated_derivative_structure_only',
        isolated_structure_passed=all(v['status'] in ('PASS', 'N/A') for k, v in consistency['checks'].items()
                                      if k not in ('object_original_count', 'object_keys')),
        live_object_storage='not re-enumerated; source objects preserved', operating_publication_approved=False)
    if not consistency['isolated_structure_passed']:
        raise ValueError('candidate_structural_validation_failed')
    manifest = copy.deepcopy(read(BASE / 'manifest.json'))
    # Historical validation sections are not passed off as new verification.
    inherited = {k: manifest.pop(k, None) for k in ('consistency', 'stages', 'artifacts', 'artifact_sha256', 'elapsed_seconds')}
    save(OUT / 'inherited-validation.json', inherited)
    manifest.update(catalog_version=NEW_VERSION, mode='candidate', published=False,
        scope='isolated_eligibility_candidate', previous_current=BASE.name,
        run_id='catalog-cleanup-20261203', index=index,
        summary={'source': counts(selected), 'service': counts(selected)},
        eligibility={'policy_version': POLICY_VERSION, 'sha256': sha(dest / 'eligibility.json')},
        derivation={'kind': 'eligibility_subset_no_new_prices_or_embeddings',
                    'source_manifest_sha256': audit['source_sha256']['manifest.json'],
                    'price_catalog_version': BASE.name, 'persona_scores': 'exact retained per-item values; no cohort rescore',
                    'source_count': len(records), 'excluded_count': audit['counts']['excluded'],
                    'review_count': audit['counts']['review'], 'source_images': 'existing immutable objects preserved'},
        consistency=consistency)
    manifest['artifact_sha256'] = {p.name: sha(p) for p in dest.iterdir() if p.is_file() and p.name != 'manifest.json'}
    save(dest / 'manifest.json', manifest)
    # This pointer belongs only to the newly created output directory.
    (DATA / 'index/current').write_text(NEW_VERSION + '\n', encoding='utf8')
    for name in ('search-color-release.json', 'product-presentation-release.json'):
        doc = read(RELEASE / name)
        doc.update(catalog_version=NEW_VERSION, catalog_manifest_sha256=digest(manifest), approved=False,
                   version=doc['version'] + '-eligibility-candidate', inherited_source_sha256=sha(RELEASE / name))
        doc.pop('approval_id', None)
        for field in ('entries', 'outfit_exclusions'):
            if field in doc:
                doc[field] = {k: v for k, v in doc[field].items() if k in allowed}
        save(OUT / 'artifacts' / name.replace('-release', '-candidate'), doc)
    labels = copy.deepcopy(source_labels)
    labels.update(catalog_version=NEW_VERSION, catalog_manifest_sha256=digest(manifest),
        label_version=labels['label_version']+'-eligibility-candidate', scope='catalog_rebase_candidate',
        publication_policy={'approved': False, 'inherited_release_sha256': sha(RELEASE / 'style-label-release.json')})
    labels['items'] = {k: v for k, v in labels['items'].items() if k in allowed}
    labels['held'] = {k: v for k, v in labels['held'].items() if k in allowed}
    save(OUT / 'artifacts/style-label-candidate.json', labels)
    print(json.dumps({'catalog': NEW_VERSION, 'items': len(selected), 'vectors': len(new_ids),
        'inherited_labels': len(labels['items']), 'held_labels': len(labels['held']), 'published': False}))


if __name__ == '__main__':
    main()
