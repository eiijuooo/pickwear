"""Publish only validated observations; retain operating prices and immutable raw proof."""
import copy
import json
import shutil
import time
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.style_artifact import digest,RELEASE_SCOPE
from common.style_policy import StyleStore
from data_pipeline.s8_publish import validate_artifacts
from tools.price_label_candidate import environment,style_env,ancillary_env
from .audit import ROOT,read,save,sha
from .recovery_plan import DEST
from .recovery_candidate import DATA,ARTIFACTS,version,OPERATING
from .railway_release import now

RELEASE=DEST/'release-data'
APPROVAL='user-20261209-label-eligibility-release-with-operating-prices'


def runtime_env(root=RELEASE):
    path=root/'style-label-release.json';doc=read(path)
    return {**style_env(path,doc,'production'),**ancillary_env(root,'release'),
        'STYLE_ALLOW_REVIEW':'0','STYLE_ALLOW_FIXTURE':'0','STYLE_LABEL_DELTA_PATH':'',
        'CATALOG_RUNTIME':'production','SEARCH_COLOR_RUNTIME':'production','PRODUCT_PRESENTATION_RUNTIME':'production',
        'OUTFIT_SELECTION_POLICY':'complete-first-v1','STYLE_V2_ENABLED':'1','STYLE_RANK_BONUS':'0.02'}


def main():
    assert read(DEST/'changed-path-asgi.json')['passed']
    assert all(read(DEST/'candidate-checks.json')['checks'].values())
    assert not RELEASE.exists(),'release_exists_do_not_republish'
    catalog=version();src=DATA/'index'/catalog;manifest=read(src/'manifest.json')
    for name,h in manifest['artifact_sha256'].items():assert sha(src/name)==h,name
    inventory=read(DEST/'object-inventory.json')
    class Store:
        def list(self,prefix):return inventory['objects'][prefix]
    assets={r['item_id']:r for r in pq.read_table(src/'assets.snapshot.parquet').to_pylist()}
    archived={r['item_id']:r for path in (OPERATING/'assets.snapshot.parquet',ROOT/'output/catalog-final-20261203/archived-assets.parquet')
        for r in pq.read_table(path).to_pylist() if r['item_id'] not in assets}
    checks=validate_artifacts(src,pq.read_table(src/'items.parquet').to_pylist(),assets,Store(),9680,archived)
    save(DEST/'publication-validation.json',checks)
    assert checks['passed'],'S8_physical_gate_failed'
    base=read(ARTIFACTS/'style-label-candidate.json');delta=read(ARTIFACTS/'style-label-delta-candidate.json')
    items={**base['items'],**delta['items']};source_proof={**base['source_records'],**delta['source_records']}
    used={x['raw_sha256'] for x in items.values()};source_proof={k:v for k,v in source_proof.items() if k in used}
    unpromoted=copy.deepcopy(items)
    for key,label in items.items():
        if label['publication']=='review_candidate':label['publication']='accepted_auto'
        assert all(label[k]==unpromoted[key][k] for k in label if k!='publication')
    folder=RELEASE/'catalog/index'/catalog;folder.mkdir(parents=True)
    for p in src.iterdir():
        if p.is_file() and p.name not in ('manifest.json','eligibility.json'):shutil.copyfile(p,folder/p.name)
    admission=read(src/'eligibility.json')
    for key,label in items.items():admission['inherited_labels'][key]['label_sha256']=digest(label)
    save(folder/'eligibility.json',admission)
    manifest.update(mode='final',published=True,scope='published_eligibility_subset',consistency=checks,
        run_id='catalog-maintenance-r5-'+catalog,approval_id=APPROVAL,
        publication={'candidate_manifest_sha256':sha(src/'manifest.json'),'approved_at':now(),
            'object_inventory_sha256':sha(DEST/'object-inventory.json'),'price_refresh_complete':False})
    manifest['eligibility']['sha256']=sha(folder/'eligibility.json')
    manifest['artifact_sha256']['eligibility.json']=sha(folder/'eligibility.json')
    save(folder/'manifest.json',manifest);(folder.parent/'current').write_text(catalog+'\n')
    held={k:v for k,v in {**base['held'],**delta['held']}.items() if k not in items}
    labels={**base,'scope':RELEASE_SCOPE,'label_version':'style-r2-recovery-'+catalog,
        'publication_policy':{'approved':True,'approval_id':APPROVAL,'automatic_labels_not_human_review':True,
            'held_never_published':True,'scope':'individually validated observations; incomplete classification remains explicit'},
        'catalog_manifest_sha256':digest(manifest),'items':items,'held':held,'source_records':source_proof}
    labels.pop('base_release_sha256',None)
    save(RELEASE/'style-label-release.json',labels)
    for kind in ('search-color','product-presentation'):
        doc=read(ARTIFACTS/(kind+'-candidate.json'))
        doc.update(approved=True,approval_id=APPROVAL,catalog_manifest_sha256=digest(manifest),version=doc['version']+'-release')
        save(RELEASE/(kind+'-release.json'),doc)
    started=time.monotonic()
    with environment(runtime_env()):cat=Catalog(RELEASE/'catalog');styles=StyleStore(cat)
    assert len(cat.items)==9705 and len(styles.labels)==len(items)
    assert sha(folder/'items.parquet')==sha(src/'items.parquet')
    save(DEST/'publication-receipt.json',{'at_kst':now(),'approval':APPROVAL,'catalog':catalog,
        'label_version':labels['label_version'],'label_count':len(items),'held_count':len(held),
        'prior_operating_labels':8306,'retained_operating_labels':len(base['items']),
        'newly_published_labels':len(delta['items']),'removed_operating_label_count':8306-len(base['items']),
        'catalog_manifest_sha256':sha(folder/'manifest.json'),'label_release_sha256':sha(RELEASE/'style-label-release.json'),
        'source_evidence_unchanged':True,'price_file_same_as_verified_candidate':True,'latest_price_refresh':False,
        'runtime_admission_seconds':time.monotonic()-started,'human_review_count_new':0,'production_activated':False,
        'artifacts':{p.relative_to(RELEASE).as_posix():sha(p) for p in RELEASE.rglob('*') if p.is_file()}})
    print(json.dumps({'publication_files_prepared':True,'catalog':catalog,'labels':len(items),'held':len(held),
        'release_sha256':sha(RELEASE/'style-label-release.json'),'activated':False}))


if __name__=='__main__':main()
