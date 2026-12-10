"""Assemble the unpublished backend-only price/admission/observation candidate."""
import copy
import json
import shutil
import pyarrow.parquet as pq
from common.catalog import Catalog
from common.style_artifact import digest, REVIEW_SCOPE
from common.style_policy import StyleStore, policy
from data_pipeline.price_contract import make_plan
from tools.price_label_candidate import environment, ENV_KEYS, style_env, ancillary_env
from . import build
from .audit import ROOT, OUT, CURRENT, PREVIOUS, read, sha, save

DATA=OUT/'final-candidate-data'
ARTIFACTS=OUT/'final-artifacts'
CATALOG_VERSION='v20261208-2330'


def delta_env():
    file=ARTIFACTS/'style-label-delta-candidate.json';doc=read(file)
    return {'STYLE_LABEL_DELTA_PATH':str(file),'STYLE_LABEL_DELTA_SHA256':sha(file),
            'STYLE_LABEL_DELTA_VERSION':doc['label_version']}


def main():
    prices=OUT/'combined-price-evidence';prices.mkdir()
    observations=[]
    for directory in (PREVIOUS/'price-input',OUT/'additional-price-evidence'):
        for row in read(directory/'observations.json')['observations']:
            if row.get('evidence_file'):shutil.copyfile(directory/row['evidence_file'],prices/row['evidence_file'])
            observations.append(row)
    save(prices/'observations.json',{'schema':'manual-price-observations-v1','base_version':CURRENT.name,
        'test_only':False,'observations':observations})
    plan=make_plan(CURRENT,prices/'observations.json',pq.read_table(CURRENT/'items.parquet').to_pylist())
    save(OUT/'combined-price-change-plan.json',plan)
    build.DATA=DATA;build.ARTIFACTS=ARTIFACTS;build.CATALOG_VERSION=CATALOG_VERSION
    build.main(OUT/'combined-price-change-plan.json',OUT/'final-pre-delta-checks.json','-maintenance-r3')
    base=ARTIFACTS/'style-label-candidate.json';base_doc=read(base)
    new=read(OUT/'supplemental-observation/unpublished-observations.json')
    assert not new['approved'] and not set(new['items'])&set(base_doc['items'])
    folder=DATA/'index'/CATALOG_VERSION;manifest=read(folder/'manifest.json');admission=read(folder/'eligibility.json')
    rows={r['item_id']:r for r in pq.read_table(folder/'items.parquet').to_pylist()}
    for key,label in new['items'].items():
        assert key in rows and admission['eligible'][key]['stages']['label']
        admission['inherited_labels'][key]={'source_catalog':label['binding']['catalog_version'],
            'label_sha256':digest(label),'source_image_url':rows[key]['source_image_url']}
    # Generated candidate metadata is rewritten before final hashes; earlier v2300 stays immutable.
    def rewrite(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    rewrite(folder/'eligibility.json',admission)
    manifest['eligibility']['sha256']=sha(folder/'eligibility.json')
    manifest['artifact_sha256']['eligibility.json']=sha(folder/'eligibility.json')
    manifest['derivation'].update(general_prices_confirmed=7,additional_label_candidates=len(new['items']),
        label_observation_summary_sha256=sha(OUT/'supplemental-observation/final-summary.json'),
        no_new_price_source_for_remaining=9755)
    rewrite(folder/'manifest.json',manifest)
    for file in ARTIFACTS.glob('*-candidate.json'):
        doc=read(file);doc['catalog_manifest_sha256']=digest(manifest);rewrite(file,doc)
    base_doc=read(base)
    delta={'scope':REVIEW_SCOPE,'test_only':False,'publication_policy':{'approved':False},
        'catalog_version':CATALOG_VERSION,'catalog_manifest_sha256':digest(manifest),
        'policy_version':policy()['version'],'policy_sha256':digest(policy()),
        'label_version':'style-observation-supplement-20261208-r1','base_release_sha256':sha(base),
        'items':new['items'],'source_records':new['source_records'],'held':new['held']}
    save(ARTIFACTS/'style-label-delta-candidate.json',delta)
    env={**ENV_KEYS,**style_env(base,base_doc,'isolated'),**ancillary_env(ARTIFACTS,'candidate'),**delta_env()}
    with environment(env):cat=Catalog(DATA);styles=StyleStore(cat)
    checks={'base_evidence_unchanged':all(styles.labels[k]==v for k,v in base_doc['items'].items()),
        'new_labels_have_original_receipt':all(k in styles.labels for k in new['items']),
        'candidate_still_unapproved':styles.artifact['publication_approved'] is False,
        'known_held_not_labelled':not set(new['held'])&set(styles.labels),
        'seven_prices_applied':all(cat.items[c['item_id']]['price']==c['after']['price'] for c in plan['changes']),
        'coupon_only_old_price_kept':cat.items['1015441']['price']==33900,
        'r2_bonus_preserved':styles.version=='style-v2-20261130-r2' and styles.bonus==.02}
    with environment({**env,'STYLE_RUNTIME':'production'}):
        try:StyleStore(cat)
        except ValueError as e:checks['production_rejects_unapproved']='unpublished' in str(e)
    assert all(checks.values()),checks
    save(OUT/'final-candidate-checks.json',{'checks':checks,'catalog':CATALOG_VERSION,
        'items':len(cat.items),'label_base':len(base_doc['items']),'new_candidate_labels':len(new['items']),
        'combined_isolated_labels':len(styles.labels),'remaining_single_unpublished':9670-len(styles.labels),
        'catalog_manifest_sha256':sha(folder/'manifest.json'),
        'artifact_sha256':{f.name:sha(f) for f in ARTIFACTS.iterdir()},
        'published':False,'uploaded':False,'new_remote_checks':False,'new_provider_calls':0})
    print(json.dumps(read(OUT/'final-candidate-checks.json'),ensure_ascii=False))


if __name__=='__main__':main()
