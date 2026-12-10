"""Prepare a non-published snapshot from existing vectors and price evidence."""
import copy
import json
import shutil
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.catalog_admission import row_hash
from common.style_artifact import digest
from data_pipeline.persona_scores import score_items, load_registry
from data_pipeline.catalog_io import write_table
from data_pipeline.derive_no_newness import representatives
from data_pipeline.s7_index import build_index
from tools.price_label_candidate import environment, style_env, ancillary_env, ENV_KEYS
from common.style_policy import StyleStore
from .audit import ROOT, OUT, BASE, CURRENT, RELEASE, PREVIOUS, read, save, sha, VERSION

CATALOG_VERSION = 'v20261208-2300'
DATA = OUT/'candidate-data'
ARTIFACTS = OUT/'artifacts'


def main(price_plan=None,checks_path=None,artifact_suffix='-maintenance-r2'):
    if DATA.exists():raise ValueError('existing_candidate_preserved')
    audit=read(OUT/'audit-summary.json')
    if sha(OUT/'decisions.jsonl')!=audit['hashes']['decisions']:raise ValueError('decisions_changed')
    records={r['item_id']:r for r in map(json.loads,(OUT/'decisions.jsonl').read_text().splitlines())}
    original=pq.read_table(BASE/'items.parquet')
    old={r['item_id']:r for r in original.to_pylist()}
    current={r['item_id']:r for r in pq.read_table(CURRENT/'items.parquet').to_pylist()}
    selected=[copy.deepcopy(current.get(k,old[k])) for k,r in records.items() if r['decision']['status']=='eligible']
    after={r['item_id']:r for r in selected}
    price_plan=price_plan or PREVIOUS/'price-change-plan.json'
    for change in read(price_plan)['changes']:
        if change['item_id'] in after:after[change['item_id']].update(change['after'])
    dest=DATA/'index'/CATALOG_VERSION;dest.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(selected,schema=original.schema),dest/'items.parquet')
    for name in ('assets.snapshot.parquet',):
        table=pq.read_table(BASE/name)
        pq.write_table(pa.Table.from_pylist([r for r in table.to_pylist() if r['item_id'] in after],schema=table.schema),dest/name)
    for name in ('persona_registry.json','collection_source.json'):
        shutil.copyfile(CURRENT/name,dest/name)
    ids=read(BASE/'item_ids.json');matrix=np.load(BASE/'item_embeddings.npy',allow_pickle=False)
    index=build_index(selected,ids,matrix,dest)
    scores,persona=score_items(selected,load_registry(CURRENT/'persona_registry.json'))
    write_table(dest/'item_persona_scores.parquet',scores)
    keys=[p['key'] for p in read(CURRENT/'persona_registry.json')['personas']]
    new_ids=read(dest/'item_ids.json');new_matrix=np.load(dest/'item_embeddings.npy',allow_pickle=False)
    reps,centroids=representatives(scores,new_ids,new_matrix,keys)
    np.save(dest/'persona_centroids.npy',centroids,allow_pickle=False)
    save(dest/'persona_representatives.json',{'keys':keys,'items':reps})
    source_labels=read(RELEASE/'style-label-release.json')
    keep_labels={k:v for k,v in source_labels['items'].items() if k in after and records[k]['stages']['label']}
    price_rows=list(__import__('csv').DictReader((PREVIOUS/'price-changes-reviewed.csv').open(encoding='utf-8-sig')))
    sold=next(r for r in price_rows if r['item_id']=='5110280')
    admission={'policy_version':VERSION,'catalog_version':CATALOG_VERSION,'source_catalog':CURRENT.name,
        'source_manifest_sha256':sha(CURRENT/'manifest.json'),'original_count':len(records),
        'decision_sha256':audit['hashes']['decisions'],
        'eligible':{k:{'source_row_sha256':r['source_row_sha256'],'current_row_sha256':row_hash(after[k]),'stages':r['stages']}
                    for k,r in records.items() if k in after},
        'blocked':{k:{**r['decision'],'item_id':k,'name':r['source_row']['name']} for k,r in records.items() if k not in after},
        'availability':{'5110280':{'item_id':'5110280','name':after['5110280']['name'],
            'product_url':after['5110280']['product_url'],'status':'sold_out','checked_at':sold['checked_at'],
            'evidence_sha256':sold['evidence_sha256'],'option_stock_verified':False,'source':'seller_page_observation'}},
        'inherited_labels':{k:{'source_catalog':v['binding']['catalog_version'],'label_sha256':digest(v),
            'source_image_url':after[k]['source_image_url']} for k,v in keep_labels.items()}}
    save(dest/'eligibility.json',admission)
    manifest=copy.deepcopy(read(CURRENT/'manifest.json'))
    for field in ('stages','artifacts','artifact_sha256','consistency'):manifest.pop(field,None)
    manifest.update(catalog_version=CATALOG_VERSION,mode='candidate',published=False,
        scope='isolated_eligibility_candidate',previous_current=CURRENT.name,index=index,persona=persona,
        summary={'source':{'rows':len(after)},'service':{'rows':len(after)}},
        eligibility={'policy_version':VERSION,'sha256':sha(dest/'eligibility.json')},
        consistency={'passed':False,'isolated_structure_passed':True},
        derivation={'kind':'stage_admission_and_evidence_backed_prices','new_embeddings':0,
            'price_change_plan_sha256':sha(price_plan),
            'source_items_sha256':sha(CURRENT/'items.parquet'),'restored_pack_source_sha256':sha(BASE/'items.parquet'),
            'full_price_refresh_complete':False,'upstream_restriction':'no_authorized_bulk_price_feed'})
    manifest['artifact_sha256']={p.name:sha(p) for p in dest.iterdir() if p.is_file()}
    save(dest/'manifest.json',manifest)
    (DATA/'index/current').write_text(CATALOG_VERSION+'\n')
    artifact=copy.deepcopy(source_labels)
    artifact.update(catalog_version=CATALOG_VERSION,catalog_manifest_sha256=digest(manifest),
        label_version=source_labels['label_version']+artifact_suffix,scope='catalog_rebase_candidate',
        publication_policy={'approved':False,'source_artifact_sha256':sha(RELEASE/'style-label-release.json')})
    artifact['items']=keep_labels
    artifact['held']={k:v for k,v in artifact['held'].items() if k in after and records[k]['stages']['label']}
    save(ARTIFACTS/'style-label-candidate.json',artifact)
    for kind in ('search-color','product-presentation'):
        doc=copy.deepcopy(read(RELEASE/(kind+'-release.json')))
        doc.update(catalog_version=CATALOG_VERSION,catalog_manifest_sha256=digest(manifest),
                   version=doc['version']+artifact_suffix,approved=False)
        doc.pop('approval_id',None)
        for field in ('entries','outfit_exclusions'):
            if field in doc:doc[field]={k:v for k,v in doc[field].items() if k in after}
        save(ARTIFACTS/(kind+'-candidate.json'),doc)
    with environment({**ENV_KEYS,**style_env(ARTIFACTS/'style-label-candidate.json',artifact,'isolated'),
                      **ancillary_env(ARTIFACTS,'candidate')}):
        cat=Catalog(DATA);styles=StyleStore(cat)
    source_pos={k:n for n,k in enumerate(ids)}
    checks={'vectors_exactly_reused':all(np.array_equal(new_matrix[n],matrix[source_pos[k]]) for n,k in enumerate(new_ids)),
        'no_blocked_index_ids':not(set(new_ids)&set(admission['blocked'])),
        'pack_search_only':all(cat.items[k]['purchase_unit']['outfit_eligible'] is False for k,r in records.items() if r['change']=='search_restored'),
        'sold_out_not_new_purchase':not cat.items['5110280']['service_eligibility']['stages']['search'],
        'retained_label_evidence_exact':all(v==source_labels['items'][k] for k,v in styles.labels.items()),
        'manifest_loads':True,'production_isolation':False}
    with environment({'CATALOG_RUNTIME':'production'}):
        try:Catalog(DATA)
        except ValueError as e:checks['production_isolation']='not_verified_published' in str(e)
    if not all(checks.values()):raise ValueError(str(checks))
    checks_path=checks_path or OUT/'candidate-checks.json'
    save(checks_path,{'checks':checks,'catalog':CATALOG_VERSION,'items':len(cat.items),
        'new_purchase_search_items':len(cat.items)-1,'labels':len(styles.labels),'held':len(artifact['held']),
        'vectors':len(new_ids),'new_AI_calls':0,'published':False,
        'catalog_manifest_sha256':sha(dest/'manifest.json'),
        'artifacts':{p.name:sha(p) for p in ARTIFACTS.iterdir()},'real_redis_or_http':False})
    print(json.dumps(read(checks_path),ensure_ascii=False))


if __name__=='__main__':main()
