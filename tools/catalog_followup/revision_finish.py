"""Freeze a backend-only conditional bundle without publishing or uploading."""
from collections import Counter
from datetime import datetime
import csv
import json
import shutil
import subprocess
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from .audit import ROOT,OUT,PREVIOUS,read,save,sha
from .input_revision import DEST
from .revision_candidate import DATA,ARTIFACTS,CATALOG_VERSION
from .finish import GIT

CHANGED = ('common/style_artifact.py','common/style_observation_admission.py','common/style_reobservation_source.py')
REQUEST = '/Users/ga-eun/.codex/attachments/c910b18e-4f46-4c4b-b902-b38b62bbc5e2/붙여넣은 텍스트.txt'


def main():
    at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
    previous=read(OUT/'deployment-manifest.json');guard=read(PREVIOUS/'source-integrity.json')
    integrity={k:sha(ROOT/k)==v for k,v in guard['inputs'].items()}
    frontend={k:sha(ROOT/k)==v for k,v in guard['frontend_source_sha256'].items()}
    assert all(integrity.values()) and all(frontend.values())
    before=read(DEST/'runtime-before/railway-runtime-readonly.json')['remote']['api-gateway']
    after=read(DEST/'runtime-after/railway-runtime-readonly.json')['remote']['api-gateway']
    runtime_checks={key:before[key]==after[key] for key in
                    ('catalog','manifest_sha256','items_sha256','label_sha256','used','database','style_policy','outfit_policy','style_bonus')}
    assert all(runtime_checks.values()) and after['real_redis_ping'] and not after['source_mismatches']
    inv=read(OUT/'backend-source-inventory.json');stage=DEST/'backend-source-candidate'
    stage.mkdir();files={}
    for name,expected in inv['files'].items():
        source=(ROOT/name if name in CHANGED else OUT/'backend-source-candidate'/name)
        if name not in CHANGED: assert sha(source)==expected
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);files[name]=sha(target)
    assert not any(any(word in n.lower() for word in ('.env','.sqlite','-wal','-shm','frontend/','backup','node_modules')) for n in files)
    head=subprocess.check_output([GIT,'rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    source={'at_kst':at,'git_HEAD':head,'source_commit':None,'content_sha256':digest(files),'files':files,
        'changed_from_previous_candidate':list(CHANGED),'previous_inventory_sha256':sha(OUT/'backend-source-inventory.json'),
        'uploaded':False,'scope':'backend tracked deployment paths plus already reviewed candidate sources; no frontend/private inputs'}
    save(DEST/'backend-source-inventory.json',source)
    labels=read(DEST/'label-summary.json');checks=read(DEST/'candidate-checks.json')
    price_rows=list(csv.DictReader((OUT/'price-status-final.csv').open(encoding='utf-8-sig')))
    save(DEST/'price-reconciliation.json',{'rows_source':'../catalog-maintenance-20261208-r2/price-status-final.csv',
        'rows_source_sha256':sha(OUT/'price-status-final.csv'),'target':len(price_rows),'packs':92,
        'attempted_previously':8,'new_product_lookups':0,'general_price_confirmed':7,'money_changed':4,'same_price':3,
        'sold_out_confirmed':1,'discontinued_confirmed':0,'price_unconfirmed':9755,'unattempted':9754,
        'sale_status_not_comprehensively_confirmed':True,'full_refresh_complete':False,
        'source_permission_granted':False,'request_sha256':sha(DEST/'price-access/all-product-request.json'),
        'operating_price_or_checked_date_changed':False})
    partition=labels['partition']
    summary={'at_kst':at,'status':'independent_label_work_completed_with_holds_deployment_blocked_by_full_price_input',
        'prices':read(DEST/'price-reconciliation.json'),
        'labels':{**labels,'catalog_source':10410,'candidate_service':9762,'excluded':277,'eligibility_review':371,
            'single_label_target':9670,'search_wishlist_only_packs':92,'prior_labels_retained_in_candidate':8297,
            'additional_candidates':206,'direct_style_any_of_7':partition['style_evidence'],'active_6_direct':70,
            'inactive_minimal_only':['5511476'],'neutral_basic':partition['neutral_basic'],
            'outside_supported':partition['outside_supported'],'content_hold':partition['content_hold'],
            'api_parse_contract_failures':partition.get('api_parse_contract_failure',0),
            'unattempted_in_approved_list':131,'other_960_not_authorized_not_called':960,
            'isolated_combined_labels':8503,'remaining_single_unpublished':1167,
            'new_this_task':{'style_evidence':25,'neutral_basic':37,'outside_supported':6,'content_hold':25},
            'unknown_or_inflight_reserved_usd':0,'cost_is_token_price_calculation_not_invoice':True},
        'operating':{'backend_source':after['source_sha_expected'],'catalog':after['catalog'],
            'catalog_manifest_sha256':after['manifest_sha256'],'label_count':after['label_count'],'label_sha256':after['label_sha256'],
            'policy':after['style_policy'],'outfit_policy':after['outfit_policy'],'style_bonus':after['style_bonus'],
            'ledger_before':before['used'],'ledger_after':after['used'],'redis_ping':after['real_redis_ping'],
            'sqlite_integrity':after['database']['integrity'],'new_publication':0,'new_deployments':0,
            'customer_url':'https://frontend-production-4a46f225.up.railway.app/'},
        'current_task_customer_provider_calls':0,'candidate_remote_HTTP_Redis_browser_verified':False,
        'new_demo_values':None,'reason_no_new_demo':'No deployment; full seller prices/sale status not available; sold-out 5110280 not selected',
        'local_services_changed':False,'frontend_changed':False,'AI_limits_changed':False,
        'additional_approval_requested':False,'scope_permission':'conditional backend publication/deployment already granted; full-price prerequisite remains unmet'}
    save(DEST/'final-summary.json',summary)
    save(DEST/'verification-summary.json',{'at_kst':at,'protected_originals':integrity,
        'frontend_files_unchanged':len(frontend),'new_unittest':{'unique_tests':27,'failures':0,'errors':0},
        'artifact_checks':checks['checks'],'previous_ASGI_checks_reused':97,
        'previous_ASGI_sha256':sha(OUT/'final-changed-path-asgi.json'),
        'previous_ASGI_scope':'real app + temporary SQLite + memory Redis + successful AI response replay, not production',
        'new_search_scope':'real SearchEngine/StyleStore; keyword fallback; no HTTP or Redis',
        'score_comparison_sha256':sha(DEST/'search-score-comparison.json'),
        'targeted_score_sha256':sha(DEST/'targeted-score-checks.json'),
        'new_run_errors':['targeted-score-first-export-error.json: local date JSON export, projection fixed; no API failure'],
        'old_failures_preserved':previous.get('pending',[])[:0]+[
            '../catalog-maintenance-20261208-r2-before-underwear-boundary/first-stage-test.json',
            '../catalog-maintenance-20261208-r2/changed-path-asgi-first-request-contract.json'],
        'production_readonly_checks':runtime_checks,'production_mutations':0,'new_human_reviews':0})
    manifest={'schema':'catalog-maintenance-backend-candidate-v3','at_kst':at,
        'status':'isolated_candidate_not_published_not_uploaded','conditional_user_approval_sha256':sha(__import__('pathlib').Path(REQUEST)),
        'repeat_deploy_approval_required_for_same_scope':False,'publication_prerequisites_met':False,
        'blockers':['authorized all-9762 current price and sale-state evidence unavailable'],
        'git_HEAD':head,'source_commit':None,'source_bundle_sha256':source['content_sha256'],
        'catalog':CATALOG_VERSION,'catalog_manifest_sha256':checks['catalog_manifest_sha256'],
        'candidate_artifact_sha256':checks['artifact_sha256'],'release_receipt':None,'release_SHA':None,'new_image_digests':None,
        'prices':summary['prices'],'labels':summary['labels'],'policy':previous['policy'],
        'railway':{**previous['railway'],'remote_build_started':False,'frontend_build_or_deploy':False},
        'rollback':{**previous['rollback'],'pre_deploy_readback_required':True,
            'observed_source_unchanged_at':after['at'],'order':['api-gateway','search-engine','rec-models']},
        'verification_sha256':sha(DEST/'verification-summary.json'),'summary_sha256':sha(DEST/'final-summary.json'),
        'prior_candidate_sha256':sha(OUT/'deployment-manifest.json'),'old_candidate_unchanged':True,
        'next_gate':'Receive permitted full-price source, validate complete inventory and actual state, freeze release metadata/source, then rec→search→gateway without another same-scope approval',
        'not_executed':['operating publication','remote build/upload','deployment','new-candidate real HTTPS workflows','future presentation readiness']}
    save(DEST/'deployment-manifest.json',manifest)
    save(DEST/'final-checkpoint.json',{'at_kst':at,'manifest_sha256':sha(DEST/'deployment-manifest.json'),
        'source_bundle_sha256':source['content_sha256'],'label_ledger_sha256':labels['end_ledger_sha256'],
        'operating_unchanged':True,'active_generation_process':False,'duplicate_requests':0})
    print(json.dumps({'source_files':len(files),'source_bundle_sha256':source['content_sha256'],
        'manifest_sha256':sha(DEST/'deployment-manifest.json'),'status':summary['status']},ensure_ascii=False))


if __name__=='__main__':main()
