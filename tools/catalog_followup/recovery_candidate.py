"""Eligibility/labels only: inherit operating prices, dates and source vectors."""
import copy
import json
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.catalog_admission import row_hash
from common.style_artifact import digest,REVIEW_SCOPE
from common.style_policy import policy,StyleStore
from data_pipeline.persona_scores import score_items,load_registry
from data_pipeline.catalog_io import write_table
from data_pipeline.derive_no_newness import representatives
from tools.price_label_candidate import environment,ENV_KEYS,style_env,ancillary_env
from .audit import ROOT,read,save,sha
from .expanded_audit import DEST as PRIOR
from .recovery_plan import DEST

DATA=DEST/'candidate-data'
ARTIFACTS=DEST/'artifacts'
PREVIOUS=PRIOR/'candidate-data/index/v20261209-0210'
OPERATING=ROOT/'output/catalog-label-release-20261203/release-data/catalog/index/v20261203-1935'
PRICE_FIELDS=('price','list_price','discount_rate','price_checked_at')


def version():return (DATA/'index/current').read_text().strip()


def candidate_env():
    base=ARTIFACTS/'style-label-candidate.json';delta=ARTIFACTS/'style-label-delta-candidate.json'
    return {**ENV_KEYS,**style_env(base,read(base),'isolated'),**ancillary_env(ARTIFACTS,'candidate'),
        'STYLE_LABEL_DELTA_PATH':str(delta),'STYLE_LABEL_DELTA_SHA256':sha(delta),
        'STYLE_LABEL_DELTA_VERSION':read(delta)['label_version']}


def main():
    if DATA.exists() or ARTIFACTS.exists():raise ValueError('candidate_exists_preserve_it')
    catalog='v'+datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d-%H%M')
    table=pq.read_table(PREVIOUS/'items.parquet');rows=table.to_pylist()
    operating={r['item_id']:r for r in pq.read_table(OPERATING/'items.parquet').to_pylist()}
    current={r['item_id']:r for r in rows};shared=set(current)&set(operating)
    before=read(DEST/'predeploy.json')['runtime']['api-gateway']
    assert sha(OPERATING/'items.parquet')==before['items_sha256']
    assert sha(OPERATING/'manifest.json')==before['manifest_sha256']
    changes=[]
    for row in rows:
        key=row['item_id']
        if key not in operating:continue
        previous={k:row[k] for k in PRICE_FIELDS}
        for field in PRICE_FIELDS:row[field]=operating[key][field]
        if previous!={k:row[k] for k in PRICE_FIELDS}:changes.append({'item_id':key,
            'separate_price_candidate':previous,'inherited_operating':{k:row[k] for k in PRICE_FIELDS}})
        assert row_hash(row)==row_hash(operating[key]),'nonprice_drift/'+key
    folder=DATA/'index'/catalog;folder.mkdir(parents=True)
    for p in PREVIOUS.iterdir():
        if p.is_file() and p.name not in ('manifest.json','eligibility.json','items.parquet','item_persona_scores.parquet','persona_representatives.json','persona_centroids.npy'):
            shutil.copyfile(p,folder/p.name)
    pq.write_table(pa.Table.from_pylist(rows,schema=table.schema),folder/'items.parquet')
    scores,persona=score_items(rows,load_registry(folder/'persona_registry.json'))
    write_table(folder/'item_persona_scores.parquet',scores)
    keys=[x['key'] for x in read(folder/'persona_registry.json')['personas']]
    ids=read(folder/'item_ids.json');vectors=np.load(folder/'item_embeddings.npy',allow_pickle=False)
    reps,centroids=representatives(scores,ids,vectors,keys)
    np.save(folder/'persona_centroids.npy',centroids,allow_pickle=False)
    save(folder/'persona_representatives.json',{'keys':keys,'items':reps})
    base=read(PRIOR/'artifacts/style-label-candidate.json');delta=read(PRIOR/'artifacts/style-label-delta-candidate.json')
    extra=read(DEST/'unpublished-observations.json')
    assert not set(extra['items'])&(set(base['items'])|set(delta['items']))
    delta['items'].update(extra['items']);delta['source_records'].update(extra['source_records'])
    all_labels={**base['items'],**delta['items']}
    for doc in (base,delta):doc['held']={k:v for k,v in {**doc.get('held',{}),**extra['held']}.items() if k not in all_labels}
    admission=read(PREVIOUS/'eligibility.json')
    admission.update(catalog_version=catalog,source_catalog=OPERATING.name,source_manifest_sha256=sha(OPERATING/'manifest.json'))
    for key,row in current.items():admission['eligible'][key]['current_row_sha256']=row_hash(row)
    admission['inherited_labels']={k:{'source_catalog':v['binding']['catalog_version'],'label_sha256':digest(v),
        'source_image_url':current[k]['source_image_url']} for k,v in all_labels.items()}
    save(folder/'eligibility.json',admission)
    manifest=copy.deepcopy(read(PREVIOUS/'manifest.json'))
    manifest.update(catalog_version=catalog,persona=persona,published=False,mode='candidate',
        previous_current=OPERATING.name,eligibility={**manifest['eligibility'],'sha256':sha(folder/'eligibility.json')})
    manifest['derivation'].update(previous_unpublished_candidate=PREVIOUS.name,
        full_price_refresh_complete=False,price_evidence_scope='operating_prices_and_dates_exactly_inherited; restored_packs_original',
        publication_gate='user_20261209_label_eligibility_independent_of_price_completion',
        price_source_sha256=sha(OPERATING/'items.parquet'),new_embeddings=0,
        label_summary_sha256=sha(DEST/'label-summary.json'),additional_label_candidates=len(delta['items']))
    manifest['artifact_sha256']={p.name:sha(p) for p in folder.iterdir() if p.is_file()}
    save(folder/'manifest.json',manifest);(DATA/'index/current').write_text(catalog+'\n')
    for doc in (base,delta):doc.update(catalog_version=catalog,catalog_manifest_sha256=digest(manifest),
        label_version=doc['label_version']+'-garment-recovery-r5',publication_policy={'approved':False})
    save(ARTIFACTS/'style-label-candidate.json',base)
    delta['base_release_sha256']=sha(ARTIFACTS/'style-label-candidate.json')
    save(ARTIFACTS/'style-label-delta-candidate.json',delta)
    for kind in ('search-color','product-presentation'):
        doc=read(PRIOR/'artifacts'/(kind+'-candidate.json'))
        doc.update(catalog_version=catalog,catalog_manifest_sha256=digest(manifest),version=doc['version']+'-price-preserved-r5',approved=False)
        save(ARTIFACTS/(kind+'-candidate.json'),doc)
    verify_existing()


def verify_existing():
    catalog=version();folder=DATA/'index'/catalog
    current={r['item_id']:r for r in pq.read_table(folder/'items.parquet').to_pylist()}
    operating={r['item_id']:r for r in pq.read_table(OPERATING/'items.parquet').to_pylist()}
    previous={r['item_id']:r for r in pq.read_table(PREVIOUS/'items.parquet').to_pylist()}
    shared=set(current)&set(operating);admission=read(folder/'eligibility.json')
    changes=[{'item_id':k,'separate_price_candidate':{f:previous[k][f] for f in PRICE_FIELDS},
        'inherited_operating':{f:current[k][f] for f in PRICE_FIELDS}} for k in sorted(shared)
        if any(previous[k][f]!=current[k][f] for f in PRICE_FIELDS)]
    extra=read(DEST/'unpublished-observations.json')
    all_labels={k:v for name in ('style-label-candidate.json','style-label-delta-candidate.json')
        for k,v in read(ARTIFACTS/name)['items'].items()}
    ids=read(folder/'item_ids.json')
    with environment(candidate_env()):cat=Catalog(DATA);styles=StyleStore(cat)
    checks={'all_shared_rows_exactly_operating':all(row_hash(current[k])==row_hash(operating[k]) for k in shared),
        'price_update_candidate_kept_separate':len(changes)==7,'service_count':len(cat.items)==9705,
        'original_partition':len(cat.items)+len(admission['blocked'])==10410,
        'index_exact_reuse':all(sha(folder/n)==sha(PREVIOUS/n) for n in ('item_ids.json','item_embeddings.npy','faiss.index')),
        'preserved_r4_labels':all(styles.labels[k]==v for d in ('style-label-candidate.json','style-label-delta-candidate.json') for k,v in read(PRIOR/'artifacts'/d)['items'].items()),
        'labels_match_candidate':len(styles.labels)==len(all_labels),
        'no_hold_in_labels':not set(extra['held'])&set(styles.labels),
        'soldout_block_preserved':admission['availability']['5110280']['status']=='sold_out',
        'policy_and_bonus':styles.version=='style-v2-20261130-r2' and styles.bonus==.02}
    save(DEST/'price-inheritance.json',{'shared':len(shared),'restored_packs':sorted(set(current)-set(operating)),
        'original_prices_used':True,'separate_seven_updates':changes,'full_price_refresh_completed':False,
        'operating_items_sha256':sha(OPERATING/'items.parquet')})
    save(DEST/'candidate-checks.json',{'catalog':catalog,'items':len(cat.items),'labels':len(styles.labels),
        'vectors':len(ids),'checks':checks,'published':False,'new_embeddings':0})
    assert all(checks.values()),checks
    print(json.dumps(read(DEST/'candidate-checks.json')))


if __name__=='__main__':main()
