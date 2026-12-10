"""Build an unpublished price candidate with unchanged verified observation evidence."""
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pyarrow.parquet as pq

from common.catalog import Catalog
from common.catalog_admission import load as load_admission
from common.style_artifact import digest as semantic_hash, load as load_style
from common.style_policy import calculate, policy, StyleStore
from common import search_colors, product_presentation
from data_pipeline.price_catalog import build
from data_pipeline.price_contract import make_plan, digest as file_hash, PRICE_FIELDS
from data_pipeline.state import write_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'output/catalog-label-release-20261203/release-data'
OUT = ROOT / 'output/price-label-review-20261208'
VERSION = 'v20261208-2100'
SUFFIX = '-price-20261208-r1'
ENV_KEYS = {
    'STYLE_RUNTIME':'isolated','STYLE_ALLOW_REVIEW':'1','STYLE_ALLOW_FIXTURE':'0',
    'SEARCH_COLOR_RUNTIME':'isolated','PRODUCT_PRESENTATION_RUNTIME':'isolated',
    'CATALOG_RUNTIME':'isolated','STYLE_V2_ENABLED':'1','STYLE_LABEL_DELTA_PATH':'',
}


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


@contextmanager
def environment(values):
    old = {k:os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k,v in old.items():
            if v is None: os.environ.pop(k,None)
            else: os.environ[k]=v


def style_env(path, document, runtime):
    return {'STYLE_RUNTIME':runtime,'STYLE_ALLOW_REVIEW':'1',
            'STYLE_LABEL_PATH':str(path),'STYLE_LABEL_SHA256':file_hash(path),
            'STYLE_LABEL_VERSION':document['label_version']}


def ancillary_env(directory, suffix):
    color=directory/('search-color-'+suffix+'.json')
    presentation=directory/('product-presentation-'+suffix+'.json')
    return {'SEARCH_COLOR_REVIEW_PATH':str(color),'SEARCH_COLOR_SHA256':file_hash(color),
            'PRODUCT_PRESENTATION_PATH':str(presentation),
            'PRODUCT_PRESENTATION_SHA256':file_hash(presentation)}


def main():
    data=OUT/'price-candidate-data'
    if data.exists():
        raise ValueError('existing_candidate_preserved')
    base_version=(SOURCE/'catalog/index/current').read_text().strip()
    source_base=SOURCE/'catalog/index'/base_version
    receipt=read(SOURCE.parent/'publication-receipt.json')
    for name in ('style-label-release.json','search-color-release.json','product-presentation-release.json'):
        if file_hash(SOURCE/name)!=receipt['artifacts'][name]:
            raise ValueError('source_release_digest_mismatch')
    before=pq.read_table(source_base/'items.parquet').to_pylist()
    original_manifest=read(source_base/'manifest.json')
    base_catalog=SimpleNamespace(version=base_version,manifest=original_manifest,
                                 items={r['item_id']:copy.deepcopy(r) for r in before})
    load_admission(base_catalog,source_base)
    source_label=read(SOURCE/'style-label-release.json')
    with environment(style_env(SOURCE/'style-label-release.json',source_label,'production')):
        labels,_=load_style(SOURCE/'style-label-release.json',base_catalog,policy(),calculate)
    with environment({**ancillary_env(SOURCE,'release'),
                      'SEARCH_COLOR_RUNTIME':'production','PRODUCT_PRESENTATION_RUNTIME':'production'}):
        search_colors.load(base_catalog)
        product_presentation.load(base_catalog)
    # Copy into a new output tree. Never change original data/index/current.
    base=data/'index'/base_version
    shutil.copytree(source_base,base)
    input_path=OUT/'price-input/observations.json'
    plan=make_plan(base,input_path,before)
    plan_path=OUT/'price-change-plan.json'
    if plan_path.exists():raise ValueError('existing_plan_preserved')
    write_json(plan_path,plan)
    target=build(data,VERSION,plan_path,input_path)
    after=pq.read_table(target/'items.parquet').to_pylist()
    if any({k:v for k,v in a.items() if k not in PRICE_FIELDS}!=
           {k:v for k,v in b.items() if k not in PRICE_FIELDS} for a,b in zip(before,after)):
        raise ValueError('non_price_change_cannot_reuse_observations')
    after_by={r['item_id']:r for r in after}
    admission=read(target/'eligibility.json')
    for key,label in labels.items():
        admission['inherited_labels'][key]={
            'source_catalog':label['binding']['catalog_version'],
            'label_sha256':semantic_hash(label),'source_image_url':after_by[key]['source_image_url']}
    admission['price_lineage']={
        'parent_catalog':base_version,'parent_manifest_sha256':file_hash(base/'manifest.json'),
        'source_style_sha256':file_hash(SOURCE/'style-label-release.json'),
        'non_price_fields_unchanged':True}
    write_json(target/'eligibility.json',admission)
    manifest=read(target/'manifest.json')
    manifest['eligibility']['sha256']=file_hash(target/'eligibility.json')
    manifest['artifact_sha256']['eligibility.json']=file_hash(target/'eligibility.json')
    manifest.update(scope='isolated_eligibility_candidate',mode='candidate',published=False)
    manifest['consistency']={'passed':False,'isolated_structure_passed':True,
        'basis':'local immutable vector and artifact checks; no live publication'}
    manifest['price_update']['reused_style_label_count']=len(labels)
    write_json(target/'manifest.json',manifest)
    artifacts=OUT/'price-artifact-candidates';artifacts.mkdir()
    candidate=copy.deepcopy(source_label)
    candidate.update(catalog_version=VERSION,catalog_manifest_sha256=semantic_hash(manifest),
        label_version=source_label['label_version']+SUFFIX,scope='catalog_rebase_candidate',
        publication_policy={'approved':False,'source_artifact_sha256':file_hash(SOURCE/'style-label-release.json'),
                            'reason':'price-only lineage; final publication approval pending'})
    write_json(artifacts/'style-label-candidate.json',candidate)
    for kind in ('search-color','product-presentation'):
        document=copy.deepcopy(read(SOURCE/(kind+'-release.json')))
        document.update(catalog_version=VERSION,catalog_manifest_sha256=semantic_hash(manifest),
                        version=document['version']+SUFFIX,approved=False)
        document.pop('approval_id',None)
        if kind=='product-presentation':
            for key,row in document['entries'].items():
                row['purchase_price']=after_by[key]['price']
                row['price_checked_at']=after_by[key]['price_checked_at']
        write_json(artifacts/(kind+'-candidate.json'),document)
    (data/'index/current').write_text(VERSION+'\n',encoding='utf8')
    env={**ENV_KEYS,**style_env(artifacts/'style-label-candidate.json',candidate,'isolated'),
         **ancillary_env(artifacts,'candidate')}
    with environment(env):
        catalog=Catalog(data);styles=StyleStore(catalog)
    checks={
        'all_catalog_rows_preserved':len(before)==len(after)==len(catalog.items),
        'style_labels_equal':labels==candidate['items'],
        'held_records_equal':source_label['held']==candidate['held'],
        'source_records_equal':source_label['source_records']==candidate['source_records'],
        'label_count_preserved':len(styles.labels)==len(labels),
        'vectors_unchanged':all(file_hash(base/n)==file_hash(target/n)
                               for n in ('faiss.index','item_embeddings.npy','item_ids.json')),
        'blocked_decisions_preserved':read(base/'eligibility.json')['blocked']==admission['blocked'],
        'failed_observations_preserved':all(
            {k:after_by[r['item_id']][k] for k in PRICE_FIELDS}==r['retained'] for r in plan['failures']),
        'production_candidate_rejected':False,
    }
    with environment({**env,'STYLE_RUNTIME':'production'}):
        try:load_style(artifacts/'style-label-candidate.json',catalog,policy(),calculate)
        except ValueError as error:
            checks['production_candidate_rejected']=str(error)=='unpublished_style_candidate_forbidden'
    if not all(checks.values()):raise ValueError('candidate_checks_failed:'+str(checks))
    result={'catalog':VERSION,'source_catalog':base_version,'published':False,
            'policy':'style-v2-20261130-r2','outfit_policy':'complete-first-v1','bonus':0.02,
            'price_checked_products':len(plan['changes'])+len(plan['failures']),
            'general_price_confirmed':len(plan['changes']),'money_changes':sum(r['before']['price']!=r['after']['price'] for r in plan['changes']),
            'failed_price_retained':len(plan['failures']),'unverified_catalog_prices':len(before)-len(plan['changes']),
            'labels_reused':len(labels),'new_labels':0,'new_AI_calls':0,
            'checks':checks,'local_only_not_http_or_redis_test':True,
            'candidate_files':{p.name:file_hash(p) for p in artifacts.iterdir() if p.is_file()},
            'catalog_manifest_sha256':file_hash(target/'manifest.json'),
            'source_manifest_unchanged':file_hash(source_base/'manifest.json')==file_hash(base/'manifest.json')}
    write_json(OUT/'price-candidate-verification.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
