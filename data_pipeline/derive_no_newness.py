"""V1 derivative-only build: published inputs, no raw DB/collection/embedding calls.

Build first, validate in isolation, then --publish-existing uses the normal S8 publisher.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import pyarrow.parquet as pq
from common.catalog_policy import POLICY_VERSION,DERIVED_SIGNAL_FIELDS
from common.object_store import ObjectStore
from data_pipeline.persona_scores import score_items,load_registry
from data_pipeline.catalog_io import write_table
from data_pipeline.s8_publish import validate_artifacts,publish,VERSION_PATTERN
from data_pipeline.state import write_json,writer_lock

CENTROID_LIMIT=200
SCORE_TOLERANCE=1e-12
ROOT=Path(__file__).resolve().parents[1]
REUSED=('assets.snapshot.parquet','collection_source.json','faiss.index','item_embeddings.npy',
        'item_ids.json','item_neighbors.parquet')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def representatives(scores,ids,matrix,keys):
    by={r['item_id']:r for r in scores};positions={key:i for i,key in enumerate(ids)}
    selected={key:sorted(ids,key=lambda i:(-by[i][key],i))[:CENTROID_LIMIT] for key in keys}
    means=np.stack([matrix[[positions[i] for i in selected[key]]].mean(axis=0) for key in keys])
    return selected,means


def build(data,version,old_registry_path):
    if not VERSION_PATTERN.fullmatch(version):raise ValueError('invalid_version')
    old_version=(data/'index/current').read_text().strip();base=data/'index'/old_version
    output=data/'index'/version
    if output.exists():raise ValueError('version_exists')
    manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
    if not manifest['published']:raise ValueError('base_not_published')
    old_registry=load_registry(old_registry_path)
    registry_path=ROOT/'persona/persona_registry.json';registry=load_registry(registry_path)
    if registry.get('policy_version')!=POLICY_VERSION:raise ValueError('registry_policy')
    if [(p['key'],p['name'],p['color']) for p in registry['personas']]!=[(p['key'],p['name'],p['color']) for p in old_registry['personas']]:raise ValueError('persona_identity_changed')
    items=pq.read_table(base/'items.parquet').to_pylist()
    old_scores=pq.read_table(base/'item_persona_scores.parquet').to_pylist()
    rebuilt,old_report=score_items(items,old_registry)
    keys=[p['key'] for p in registry['personas']]
    by_old={r['item_id']:r for r in old_scores}
    if any(not np.allclose([row[k] for k in keys],[by_old[row['item_id']][k] for k in keys],rtol=0,atol=SCORE_TOLERANCE) for row in rebuilt):raise ValueError('old_scores_not_reproduced')
    if old_report['rule_hits']!=manifest['persona']['rule_hits']:raise ValueError('old_rule_hits_not_reproduced')
    stripped=[{k:v for k,v in row.items() if k not in DERIVED_SIGNAL_FIELDS} for row in items]
    scores,report=score_items(stripped,registry)
    # Metamorphic invariance without modifying source files.
    varied=[{**row,'is_new_item':not bool(items[i].get('is_new_item')),'item_age_days':-999,'registered_at':None} for i,row in enumerate(stripped)]
    alternate,_=score_items(varied,registry)
    if scores!=alternate:raise ValueError('newness_score_invariance_failed')
    if [r['item_id'] for r in scores]!=sorted(r['item_id'] for r in scores):raise ValueError('score_id_order')
    if any(not np.isfinite([r[k] for k in keys]).all() or min(r[k] for k in keys)<=0 or not np.isclose(sum(r[k] for k in keys),1) for r in scores):raise ValueError('score_validation')
    ids=json.loads((base/'item_ids.json').read_text());matrix=np.load(base/'item_embeddings.npy',allow_pickle=False)
    selected,centroids=representatives(scores,ids,matrix,keys)
    old_selected,old_centroids=representatives(old_scores,ids,matrix,keys)
    alt_selected,alt_centroids=representatives(alternate,ids,matrix,keys)
    if selected!=alt_selected or not np.array_equal(centroids,alt_centroids) or not np.isfinite(centroids).all():raise ValueError('centroid_invariance')
    output.mkdir()
    for name in REUSED:shutil.copy2(base/name,output/name)
    write_table(output/'items.parquet',stripped);write_table(output/'item_persona_scores.parquet',scores)
    shutil.copy2(registry_path,output/'persona_registry.json')
    np.save(output/'persona_centroids.npy',centroids,allow_pickle=False)
    write_json(output/'persona_representatives.json',{'keys':keys,'items':selected})
    manifest.update(run_id='v1-no-newness-'+version,catalog_version=version,previous_current=old_version,
                    published=False,policy_version=POLICY_VERSION,persona_registry_sha256=sha(registry_path),persona=report)
    manifest['derivation']={'at':datetime.now(timezone.utc).isoformat(),'base_version':old_version,
       'base_manifest_sha256':sha(base/'manifest.json'),'baseline_registry_sha256':sha(old_registry_path),
       'baseline_manifest_registry_sha256':json.loads((base/'manifest.json').read_text(encoding='utf-8'))['persona_registry_sha256'],
       'baseline_scores_reproduced':True,'baseline_rule_hits_reproduced':True,
       'changed_scores':{k:sum(r[k]!=by_old[r['item_id']][k] for r in scores) for k in keys},
       'changed_centroids':{k:not np.array_equal(old_centroids[i],centroids[i]) for i,k in enumerate(keys)},
       'newness_invariance':True,'reused_sha256':{n:sha(base/n) for n in REUSED},
       'source_access':'published only; no raw access','removed_fields':list(DERIVED_SIGNAL_FIELDS)}
    # Historical pipeline stages are provenance, not this execution's work.
    manifest['base_stages']=manifest.pop('stages',[])
    manifest['stages']=[{'stage':'derive_persona','execution':'executed','in':len(items),'out':len(scores)},
                        {'stage':'reuse_index_assets','execution':'byte_copy','in':len(ids),'out':len(ids)}]
    manifest['artifacts']=sorted(p.name for p in output.iterdir())
    manifest['artifact_sha256']={p.name:sha(p) for p in output.iterdir() if p.is_file()}
    manifest['consistency']={'passed':False,'checks':{}}
    write_json(output/'manifest.json',manifest)
    return output


def validate(data,output):
    manifest=json.loads((output/'manifest.json').read_text(encoding='utf-8'))
    base=data/'index'/manifest['previous_current']
    items=pq.read_table(output/'items.parquet').to_pylist()
    assets={r['item_id']:r for r in pq.read_table(output/'assets.snapshot.parquet').to_pylist()}
    store=ObjectStore()
    original=pq.read_table(base/'items.parquet').to_pylist()
    expected=[{k:v for k,v in row.items() if k not in DERIVED_SIGNAL_FIELDS} for row in original]
    result=validate_artifacts(output,items,assets,store,sum(r['curation_status']!='rejected' for r in original))
    result['checks']['items_and_curation_preserved']={'status':'PASS' if items==expected else 'FAIL'}
    result['checks']['reused_bytes']={'status':'PASS' if all(sha(output/n)==value==sha(base/n) for n,value in manifest['derivation']['reused_sha256'].items()) else 'FAIL'}
    result['checks']['all_artifact_hashes']={'status':'PASS' if all(sha(output/n)==v for n,v in manifest['artifact_sha256'].items()) else 'FAIL'}
    result['checks']['registry']={'status':'PASS' if sha(ROOT/'persona/persona_registry.json')==manifest['persona_registry_sha256'] else 'FAIL'}
    result['passed']=all(v['status'] in ('PASS','N/A') for v in result['checks'].values())
    manifest['consistency']=result;write_json(output/'manifest.json',manifest)
    if not result['passed']:raise ValueError('derived_validation_failed')
    return manifest,store


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',required=True);parser.add_argument('--baseline-registry',type=Path)
    parser.add_argument('--publish-existing',action='store_true')
    args=parser.parse_args();data=ROOT/'data'
    with writer_lock(data/'processed/m1b.lock'),writer_lock(data/'processed/m1a.lock'):
        output=data/'index'/args.version
        if not args.publish_existing:
            if args.baseline_registry is None:raise ValueError('baseline_registry_required')
            build(data,args.version,args.baseline_registry)
        manifest,store=validate(data,output)
        if args.publish_existing:publish(data,output,manifest,store)
        print(json.dumps({'version':args.version,'published':manifest['published'],'consistency':manifest['consistency'],'derivation':manifest['derivation']},ensure_ascii=False))

if __name__=='__main__':main()
