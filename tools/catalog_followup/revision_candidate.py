"""New isolated data bundle; does not publish or change any running pointer."""
import copy
import json
import shutil
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.style_artifact import digest, REVIEW_SCOPE
from common.style_policy import StyleStore, policy
from tools.price_label_candidate import environment, ENV_KEYS, style_env, ancillary_env
from .audit import OUT, read, sha, save
from .input_revision import DEST

CATALOG_VERSION = 'v20261209-0020'
DATA = DEST/'candidate-data'
ARTIFACTS = DEST/'artifacts'
PREVIOUS = OUT/'final-candidate-data/index/v20261208-2330'


def rewrite(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def candidate_env():
    base=ARTIFACTS/'style-label-candidate.json';delta=ARTIFACTS/'style-label-delta-candidate.json'
    return {**ENV_KEYS,**style_env(base,read(base),'isolated'),**ancillary_env(ARTIFACTS,'candidate'),
        'STYLE_LABEL_DELTA_PATH':str(delta),'STYLE_LABEL_DELTA_SHA256':sha(delta),
        'STYLE_LABEL_DELTA_VERSION':read(delta)['label_version']}


def main():
    if DATA.exists() or ARTIFACTS.exists(): raise ValueError('existing_candidate_preserved')
    dest=DATA/'index'/CATALOG_VERSION;shutil.copytree(PREVIOUS,dest)
    new=read(DEST/'unpublished-observations.json')
    manifest=read(dest/'manifest.json');admission=read(dest/'eligibility.json')
    rows={r['item_id']:r for r in pq.read_table(dest/'items.parquet').to_pylist()}
    admission['catalog_version']=CATALOG_VERSION
    for key,label in new['items'].items():
        assert admission['eligible'][key]['stages']['label']
        admission['inherited_labels'][key]={'source_catalog':label['binding']['catalog_version'],
            'label_sha256':digest(label),'source_image_url':rows[key]['source_image_url']}
    rewrite(dest/'eligibility.json',admission)
    manifest.update(catalog_version=CATALOG_VERSION,published=False,mode='candidate')
    manifest['eligibility']['sha256']=sha(dest/'eligibility.json')
    manifest['artifact_sha256']['eligibility.json']=sha(dest/'eligibility.json')
    manifest['derivation'].update(additional_label_candidates=len(new['items']),
        previous_unpublished_candidate=PREVIOUS.name,previous_candidate_manifest_sha256=sha(PREVIOUS/'manifest.json'),
        label_observation_summary_sha256=sha(DEST/'label-summary.json'),
        full_price_refresh_complete=False,publication_gate='authorized_full_price_and_availability_evidence_missing')
    rewrite(dest/'manifest.json',manifest)
    (DATA/'index/current').write_text(CATALOG_VERSION+'\n')
    for name in ('style-label-candidate.json','search-color-candidate.json','product-presentation-candidate.json'):
        doc=copy.deepcopy(read(OUT/'final-artifacts'/name))
        doc.update(catalog_version=CATALOG_VERSION,catalog_manifest_sha256=digest(manifest))
        field='label_version' if name.startswith('style-') else 'version'
        doc[field]+='-r3-observation'
        save(ARTIFACTS/name,doc)
    base=ARTIFACTS/'style-label-candidate.json';base_doc=read(base)
    assert not set(new['items']) & set(base_doc['items'])
    delta={'scope':REVIEW_SCOPE,'test_only':False,'publication_policy':{'approved':False},
        'catalog_version':CATALOG_VERSION,'catalog_manifest_sha256':digest(manifest),
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),
        'label_version':'style-observation-supplement-20261209-r3','base_release_sha256':sha(base),
        'items':new['items'],'source_records':new['source_records'],'held':new['held']}
    save(ARTIFACTS/'style-label-delta-candidate.json',delta)
    env=candidate_env()
    with environment(env): cat=Catalog(DATA);styles=StyleStore(cat)
    immutable=[p.name for p in PREVIOUS.iterdir() if p.is_file() and p.name not in ('manifest.json','eligibility.json')]
    checks={
        'unchanged_price_items_vectors_scores_and_assets':all(sha(PREVIOUS/n)==sha(dest/n) for n in immutable),
        'old_label_evidence_exact':all(styles.labels[k]==v for k,v in base_doc['items'].items()),
        'old_138_candidates_exact':all(styles.labels[k]==v for k,v in read(OUT/'supplemental-observation/unpublished-observations.json')['items'].items()),
        'new_source_envelopes_admitted':all(k in styles.labels for k in new['items']),
        'all_content_holds_and_unattempted_not_labelled':not set(new['held']) & set(styles.labels),
        'unapproved_candidate':styles.artifact['publication_approved'] is False,
        'r2_and_002_preserved':styles.version=='style-v2-20261130-r2' and styles.bonus==0.02,
        'coupon_price_not_general_price':cat.items['1015441']['price']==33900,
        'soldout_blocked':not cat.items['5110280']['service_eligibility']['stages']['search'],
        'whole_pack_price_kept':cat.items['1685307']['price']==19900 and not cat.items['1685307']['purchase_unit']['outfit_eligible'],
        'catalog_inventory':len(cat.items)==9762,
    }
    with environment({**env,'STYLE_RUNTIME':'production'}):
        try: StyleStore(cat)
        except ValueError as error: checks['production_rejects_unpublished']='unpublished' in str(error)
    assert all(checks.values()),checks
    save(DEST/'candidate-checks.json',{'checks':checks,'catalog':CATALOG_VERSION,
        'items':len(cat.items),'base_labels':len(base_doc['items']),'supplemental_candidates':len(new['items']),
        'combined_isolated_labels':len(styles.labels),'remaining_single_unpublished':9670-len(styles.labels),
        'catalog_manifest_sha256':sha(dest/'manifest.json'),
        'artifact_sha256':{f.name:sha(f) for f in ARTIFACTS.iterdir()},
        'raw_review_is_human_evaluation':False,'published':False,'uploaded':False,'new_provider_calls':0})
    print(json.dumps(read(DEST/'candidate-checks.json'),ensure_ascii=False))


if __name__=='__main__':main()
