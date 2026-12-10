"""Rebuild admission/index from retained vectors; no publication or running pointer."""
import copy
import json
import shutil
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.catalog_admission import row_hash
from common.catalog_exercise import VERSION
from common.style_artifact import digest, REVIEW_SCOPE
from common.style_policy import policy, StyleStore
from data_pipeline.persona_scores import score_items, load_registry
from data_pipeline.catalog_io import write_table
from data_pipeline.derive_no_newness import representatives
from data_pipeline.s7_index import build_index
from tools.price_label_candidate import environment, ENV_KEYS, style_env, ancillary_env
from .audit import read, save, sha
from .expanded_audit import DEST, PRIOR

CATALOG_VERSION = 'v20261209-0210'
DATA = DEST/'candidate-data'
ARTIFACTS = DEST/'artifacts'
PREVIOUS = PRIOR/'candidate-data/index/v20261209-0020'


def candidate_env():
    base=ARTIFACTS/'style-label-candidate.json';delta=ARTIFACTS/'style-label-delta-candidate.json'
    return {**ENV_KEYS, **style_env(base,read(base),'isolated'), **ancillary_env(ARTIFACTS,'candidate'),
        'STYLE_LABEL_DELTA_PATH':str(delta),'STYLE_LABEL_DELTA_SHA256':sha(delta),
        'STYLE_LABEL_DELTA_VERSION':read(delta)['label_version']}


def main():
    if DATA.exists() or ARTIFACTS.exists():raise ValueError('existing_candidate_preserved')
    records={r['item_id']:r for r in map(json.loads,(DEST/'decisions.jsonl').read_text().splitlines())}
    summary=read(DEST/'eligibility-summary.json')
    assert summary['decisions_sha256']==sha(DEST/'decisions.jsonl')
    table=pq.read_table(PREVIOUS/'items.parquet');old={r['item_id']:r for r in table.to_pylist()}
    rows=[r for k,r in old.items() if records[k]['stages']['search']]
    selected={r['item_id']:r for r in rows}
    assert len(rows)==summary['service_and_price_count']
    folder=DATA/'index'/CATALOG_VERSION;folder.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows,schema=table.schema),folder/'items.parquet')
    assets=pq.read_table(PREVIOUS/'assets.snapshot.parquet')
    pq.write_table(pa.Table.from_pylist([r for r in assets.to_pylist() if r['item_id'] in selected],schema=assets.schema),folder/'assets.snapshot.parquet')
    for name in ('persona_registry.json','collection_source.json'):shutil.copyfile(PREVIOUS/name,folder/name)
    ids=read(PREVIOUS/'item_ids.json');vectors=np.load(PREVIOUS/'item_embeddings.npy',allow_pickle=False)
    index=build_index(rows,ids,vectors,folder)
    registry=load_registry(PREVIOUS/'persona_registry.json');scores,persona=score_items(rows,registry)
    write_table(folder/'item_persona_scores.parquet',scores)
    keys=[p['key'] for p in read(folder/'persona_registry.json')['personas']]
    new_ids=read(folder/'item_ids.json');new_vectors=np.load(folder/'item_embeddings.npy',allow_pickle=False)
    reps,centroids=representatives(scores,new_ids,new_vectors,keys)
    np.save(folder/'persona_centroids.npy',centroids,allow_pickle=False)
    save(folder/'persona_representatives.json',{'keys':keys,'items':reps})
    base=read(PRIOR/'artifacts/style-label-candidate.json')
    old_delta=read(PRIOR/'artifacts/style-label-delta-candidate.json')
    new=read(DEST/'unpublished-observations.json')
    keep=lambda k:k in selected and records[k]['stages']['label']
    base['items']={k:v for k,v in base['items'].items() if keep(k)}
    delta_items={k:v for k,v in old_delta['items'].items() if keep(k)}
    assert not set(new['items']) & (set(delta_items)|set(base['items']))
    delta_items.update(new['items'])
    assert all(keep(k) for k in delta_items)
    all_labels={**base['items'],**delta_items}
    prior_admission=read(PREVIOUS/'eligibility.json')
    admission={'policy_version':VERSION,'catalog_version':CATALOG_VERSION,'source_catalog':PREVIOUS.name,
        'source_manifest_sha256':sha(PREVIOUS/'manifest.json'),'original_count':len(records),
        'decision_sha256':summary['decisions_sha256'],
        'eligible':{k:{'source_row_sha256':records[k]['source_row_sha256'],
            'current_row_sha256':row_hash(v),'stages':records[k]['stages']} for k,v in selected.items()},
        'blocked':{k:{**r['decision'],'item_id':k,'name':r['source_row']['name']} for k,r in records.items() if k not in selected},
        'availability':{k:v for k,v in prior_admission['availability'].items() if k in selected},
        'inherited_labels':{k:{'source_catalog':v['binding']['catalog_version'],'label_sha256':digest(v),
            'source_image_url':selected[k]['source_image_url']} for k,v in all_labels.items()}}
    save(folder/'eligibility.json',admission)
    manifest=copy.deepcopy(read(PREVIOUS/'manifest.json'))
    manifest.update(catalog_version=CATALOG_VERSION,published=False,mode='candidate',index=index,persona=persona,
        summary={'source':{'rows':len(rows)},'service':{'rows':len(rows)}},
        eligibility={'policy_version':VERSION,'sha256':sha(folder/'eligibility.json')})
    manifest['derivation'].update(previous_unpublished_candidate=PREVIOUS.name,
        previous_candidate_manifest_sha256=sha(PREVIOUS/'manifest.json'),
        full_price_refresh_complete=False,price_evidence_scope='seven_prior_confirmations_only',
        original_10410_preserved=True,new_embeddings=0,
        publication_gate='full_price_and_availability_source_access_unresolved',
        additional_label_candidates=len(delta_items),label_summary_sha256=sha(DEST/'label-summary.json'))
    manifest['artifact_sha256']={p.name:sha(p) for p in folder.iterdir() if p.is_file()}
    save(folder/'manifest.json',manifest);(DATA/'index/current').write_text(CATALOG_VERSION+'\n')
    base.update(catalog_version=CATALOG_VERSION,catalog_manifest_sha256=digest(manifest),
        label_version=base['label_version']+'-exercise-r5',publication_policy={'approved':False})
    base['held']={k:v for k,v in base['held'].items() if keep(k) and k not in all_labels}
    save(ARTIFACTS/'style-label-candidate.json',base)
    sources={**old_delta['source_records'],**new['source_records']}
    used={v['raw_sha256'] for v in delta_items.values()};sources={k:v for k,v in sources.items() if k in used}
    held={k:v for k,v in {**old_delta['held'],**new['held']}.items() if keep(k) and k not in all_labels}
    delta={'scope':REVIEW_SCOPE,'test_only':False,'publication_policy':{'approved':False},
        'catalog_version':CATALOG_VERSION,'catalog_manifest_sha256':digest(manifest),
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),
        'label_version':'style-observation-expanded-20261209-r4',
        'base_release_sha256':sha(ARTIFACTS/'style-label-candidate.json'),
        'items':delta_items,'source_records':sources,'held':held}
    save(ARTIFACTS/'style-label-delta-candidate.json',delta)
    for kind in ('search-color','product-presentation'):
        doc=read(PRIOR/'artifacts'/(kind+'-candidate.json'))
        doc.update(catalog_version=CATALOG_VERSION,catalog_manifest_sha256=digest(manifest),
            version=doc['version']+'-exercise-r5',approved=False)
        for field in ('entries','outfit_exclusions'):
            if field in doc:doc[field]={k:v for k,v in doc[field].items() if k in selected}
        save(ARTIFACTS/(kind+'-candidate.json'),doc)
    with environment(candidate_env()):cat=Catalog(DATA);styles=StyleStore(cat)
    positions={k:n for n,k in enumerate(ids)}
    checks={'service_partition':len(cat.items)==9705,'original_partition':len(cat.items)+len(admission['blocked'])==10410,
        'all_prices_and_dates_unchanged_from_r3':all(row_hash(v)==row_hash(old[k]) for k,v in selected.items()),
        'vectors_exact_reuse':all(np.array_equal(new_vectors[n],vectors[positions[k]]) for n,k in enumerate(new_ids)),
        'blocked_ids_not_in_vector_index':not set(new_ids)&set(admission['blocked']),
        'retained_label_evidence_unchanged':all(styles.labels[k]==v for k,v in all_labels.items()),
        'policy_and_bonus':styles.version=='style-v2-20261130-r2' and styles.bonus==.02,
        'no_hold_published':not set(held)&set(styles.labels),'pack_price_preserved':cat.items['1685307']['price']==19900,
        'pack_not_outfit':not cat.items['1685307']['service_eligibility']['stages']['outfit']}
    with environment({**candidate_env(),'STYLE_RUNTIME':'production'}):
        try:StyleStore(cat)
        except ValueError as e:checks['production_rejects_unpublished']='unpublished' in str(e)
    with environment({'CATALOG_RUNTIME':'production'}):
        try:Catalog(DATA)
        except ValueError as e:checks['catalog_production_rejects_unpublished']='not_verified_published' in str(e)
    save(DEST/'candidate-checks.json',{'checks':checks,'catalog':CATALOG_VERSION,'items':len(cat.items),
        'base_labels':len(base['items']),'retained_prior_candidates':len(delta_items)-len(new['items']),
        'additional_candidates':len(new['items']),'combined_isolated_labels':len(styles.labels),
        'vectors':len(new_ids),'new_embeddings':0,'published':False,'uploaded':False})
    assert all(checks.values()),checks
    print(json.dumps(read(DEST/'candidate-checks.json'),ensure_ascii=False))


if __name__=='__main__':main()
