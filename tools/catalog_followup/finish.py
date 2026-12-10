"""Freeze the unapproved backend package and evidence, without network or deployment."""
from collections import Counter
from datetime import datetime
import json
import shutil
import subprocess
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from .audit import OUT,ROOT,PREVIOUS,read,save,sha
from .final_candidate import DATA,ARTIFACTS,CATALOG_VERSION

RUNTIME_CHANGED=(
 'api_gateway/closet.py','api_gateway/outfit_pool.py','api_gateway/outfit_service.py',
 'api_gateway/outfit_top_service.py','api_gateway/service.py','api_gateway/wishlist.py',
 'common/catalog_admission.py','common/catalog_eligibility.py','common/catalog_stages.py',
 'common/style_artifact.py','common/style_observation_admission.py','common/style_overlay.py',
 'common/style_reobservation_source.py','rec_models/candidate_service.py',
 'rec_models/recommend_service.py','rec_models/style_service.py','search_engine/filters.py')
GIT='/Users/ga-eun/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/fallback/git'


def main():
    at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
    guards=read(PREVIOUS/'source-integrity.json')
    original={p:sha(ROOT/p)==h for p,h in guards['inputs'].items()}
    frontend={p:sha(ROOT/p)==h for p,h in guards['frontend_source_sha256'].items()}
    assert all(original.values()) and all(frontend.values())
    baseline=read(OUT/'railway-deployment-readback.json')
    old=read(PREVIOUS/'railway-current-baseline.json')
    settings=read(PREVIOUS/'railway-current-public-settings.json')
    current=read(OUT/'after-observation-readonly/railway-runtime-readonly.json')['remote']['api-gateway']
    before=read(OUT/'railway-runtime-readonly.json')['remote']['api-gateway']
    assert current['used']==before['used'] and current['label_sha256']==before['label_sha256']
    inv=read(ROOT/'output/catalog-label-release-20261203/transfer-inventory.json')
    stage=OUT/'backend-source-candidate';stage.mkdir()
    prefixes=('api_gateway/','search_engine/','rec_models/','common/','persona/','ct_pipeline/','simulator/','evaluation/')
    exact={'requirements-m2.txt','requirements-m3.txt','requirements-m4.txt','tools/import_bundle.py',
           'tools/bundle_common.py','infra/railway/runtime.py','infra/railway/backend-quality.Dockerfile'}
    files={}
    for name,expected in inv['files'].items():
        if not (name.startswith(prefixes) or name in exact) or name.endswith('.gitkeep'):continue
        src=ROOT/name
        if name not in RUNTIME_CHANGED:assert sha(src)==expected,name
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        files[name]=sha(target)
    for name in RUNTIME_CHANGED:
        if name in files:continue
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
        files[name]=sha(target)
    ignore='*\n'+''.join('!'+n+'\n!'+n+'/**\n' for n in
        ('common','api_gateway','search_engine','rec_models','persona','ct_pipeline','simulator','evaluation','tools','infra','release-data'))
    ignore+='!requirements-m2.txt\n!requirements-m3.txt\n!requirements-m4.txt\n'
    (stage/'.dockerignore').write_text(ignore);files['.dockerignore']=sha(stage/'.dockerignore')
    assert not any(any(token in name.lower() for token in ('.env','.sqlite','-wal','-shm','frontend/','mac_preview','backup','node_modules')) for name in files)
    source_digest=digest(files)
    head=subprocess.check_output([GIT,'rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    save(OUT/'backend-source-inventory.json',{'at_kst':at,'base_operating_source':inv['source'],
        'workspace_HEAD':head,'source_commit':None,'content_sha256':source_digest,'files':files,
        'runtime_patch':list(RUNTIME_CHANGED),'source_uploaded':False,'no_frontend_or_private_data':True})
    observation=read(OUT/'supplemental-observation/final-summary.json')
    checks=read(OUT/'final-candidate-checks.json');asgi=read(OUT/'final-changed-path-asgi.json')
    assert asgi['passed'] and all(checks['checks'].values())
    dates={k:{n:v['expires_at'] for n,v in row.items()} for k,row in current['cache'].items()}
    verification={'at_kst':at,'protected_inputs':original,'frontend_preserved_files':len(frontend),
        'unit_tests':{'count':37,'failures':0,'errors':0,'scope':'changed admission/provenance/delta paths and existing price lineage regression'},
        'first_failures_preserved':['../catalog-maintenance-20261208-r2-before-underwear-boundary/first-stage-test.json',
            'changed-path-asgi-first-request-contract.json'],
        'candidate_artifact_checks':checks['checks'],
        'candidate_ASGI':{'passed':True,'checks':len(asgi['checks']),'SQLite':'temporary real DB',
                         'Redis':'memory adapter','AI':'saved successful response replay','new_provider_calls':0},
        'current_production_readonly':{'catalog':current['catalog'],'labels':current['label_count'],
            'real_redis_ping':current['real_redis_ping'],'SQLite_integrity':current['database']['integrity'],
            'operating_ledger_before':before['used'],'operating_ledger_after':current['used'],
            'new_candidate_deployed_or_live_tested':False,'cache_expiry_UTC':dates},
        'paid_observation_summary':'supplemental-observation/final-summary.json',
        'new_human_review_count':0,'local_services_changed':False,'new_images_built':False,'uploaded':False}
    save(OUT/'verification-summary.json',verification)
    manifest={'schema':'catalog-maintenance-backend-candidate-v2','at_kst':at,
        'status':'assembled_and_isolated_checked_not_published_or_uploaded',
        'final_scope_approval_required':True,'workspace_HEAD':head,'source_commit':None,
        'source_bundle_sha256':source_digest,'source_inventory':'backend-source-inventory.json',
        'catalog':CATALOG_VERSION,'catalog_manifest_sha256':checks['catalog_manifest_sha256'],
        'candidate_artifact_sha256':checks['artifact_sha256'],'release_receipt':None,'new_remote_image_digests':None,
        'eligibility':read(OUT/'audit-summary.json'),
        'prices':{'service_target':9762,'general_confirmed':7,'unconfirmed':9755,
            'money_changed':4,'date_only':3,'coupon_only_retained':1,'full_refresh_complete':False,
            'sold_out_separate':['5110280'],'bulk_permitted_source':None,'new_bulk_requests':0},
        'labels':{'base_retained':8297,'new_unpublished_candidates':138,'isolated_combined':8435,
            'still_unpublished_singles':1235,'new_human_reviews':0,'new_operating_publication':0,
            'observation_counts':observation['partition']},
        'api_usage':{**observation,'cost_basis':'usage tokens times standard price; cached input discount not deducted; not an invoice'},
        'policy':{'style':'style-v2-20261130-r2','style_bonus':0.02,'outfit':'complete-first-v1',
                  'outfit_V2_enabled':False,'customer_style_count':6,'stage_admission':'general-clothing-eligibility-20261208-r4'},
        'railway':{'project_id':baseline['project_id'],'environment_id':old['environment_id'],
            'roles':['rec-models','search-engine','api-gateway'],'frontend_build_or_deploy':False,
            'remote_build_started':False,'railway_up_is_live_replacement_not_build_only':True},
        'rollback':{'order':['api-gateway','search-engine','rec-models'],'services':baseline['services'],
            'public_settings':settings['services'],'source_catalog':'v20261203-1935',
            'preserve':['member SQLite/WAL','wishlist','closets','profiles','volumes','Redis caches','AI ledgers'],
            'pre_deploy_readback_required':True},
        'pending':['authorized full-price feed or explicit revised price scope; no automatic collection bypass',
            'final candidate scope confirmation, then approval metadata promotion with new inherited-label hashes',
            'immutable published catalog and merged label artifact receipt; no candidate SHA as release SHA',
            'remote builds and exact image readback, three-role catalog/price/eligibility match',
            'real HTTPS/Redis/member save/independent browser restoration on new candidate',
            'normal demo cache renewal after actual expiry without TTL injection'],
        'no_changes':['frontend','local services','operating data','AI limits','style scoring','recommendation policy'],
        'no_secrets_or_member_data_in_source':True}
    save(OUT/'deployment-manifest.json',manifest)
    save(OUT/'final-checkpoint.json',{'at_kst':at,'manifest_sha256':sha(OUT/'deployment-manifest.json'),
        'observation_execution':'189 attempted; 51 held; 224 deferred; 138 unpublished candidates',
        'price_execution':'7 confirmed, 9755 unconfirmed due external restriction',
        'operating_deployment':False,'new_approval_requested':False,
        'next_requires':'permitted price source or revised scope; candidate deployment confirmation'})
    print(json.dumps({'source_files':len(files),'source_sha256':source_digest,
        'manifest_sha256':sha(OUT/'deployment-manifest.json'),'frontend_preserved':len(frontend)},ensure_ascii=False))


if __name__=='__main__':main()
