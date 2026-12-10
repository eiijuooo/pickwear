"""Freeze the unissued backend/data bundle and the explicit full-price blocker."""
from datetime import datetime
import os
import shutil
import sqlite3
import subprocess
from zoneinfo import ZoneInfo
from common.style_artifact import digest
from .audit import ROOT, PREVIOUS, read, save, sha
from .expanded_audit import DEST, PRIOR, LEDGER
from .expanded_candidate import DATA, ARTIFACTS, CATALOG_VERSION
from .finish import GIT
from . import observation_local, observation_local_simple, observation_scoped

CHANGED=('common/catalog_admission.py','common/catalog_eligibility.py','common/catalog_stages.py',
         'common/catalog_exercise.py','common/style_artifact.py','common/style_expanded_source.py',
         'common/style_visible_scope.py','common/style_visible_admission.py')


def main():
    at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
    guard=read(PREVIOUS/'source-integrity.json')
    preserved={p:sha(ROOT/p)==h for p,h in guard['inputs'].items()}
    front={p:sha(ROOT/p)==h for p,h in guard['frontend_source_sha256'].items()}
    assert all(preserved.values()) and all(front.values())
    before=read(DEST/'runtime-before/railway-runtime-readonly.json')['remote']['api-gateway']
    after=read(DEST/'runtime-after/railway-runtime-readonly.json')['remote']['api-gateway']
    live={k:before[k]==after[k] for k in ('catalog','manifest_sha256','items_sha256','label_sha256',
         'used','database','style_policy','outfit_policy','style_bonus')}
    assert all(live.values()) and after['real_redis_ping'] and not after['source_mismatches']
    previous=read(PRIOR/'deployment-manifest.json');inventory=read(PRIOR/'backend-source-inventory.json')
    stage=DEST/'backend-source-candidate';stage.mkdir();files={}
    for name in sorted(set(inventory['files'])|set(CHANGED)):
        source=ROOT/name if name in CHANGED else PRIOR/'backend-source-candidate'/name
        if name not in CHANGED:assert sha(source)==inventory['files'][name]
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        files[name]=sha(target)
    assert not any(any(s in p.lower() for s in ('.env','.sqlite','-wal','-shm','frontend/','node_modules','backup')) for p in files)
    head=subprocess.check_output([GIT,'rev-parse','HEAD'],cwd=ROOT,text=True,
        env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}).strip()
    source={'at_kst':at,'git_HEAD':head,'source_commit':None,'files':files,'content_sha256':digest(files),
        'changed_from_previous_candidate':list(CHANGED),'previous_inventory_sha256':sha(PRIOR/'backend-source-inventory.json'),
        'uploaded':False,'scope':'allowlisted backend source only; no frontend, credentials, database or raw user records'}
    save(DEST/'backend-source-inventory.json',source)
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        target=sqlite3.connect(DEST/'ledger-after.sqlite3');db.backup(target);target.close()
    label=read(DEST/'label-summary.json');price=read(DEST/'price-summary.json')
    checks=read(DEST/'candidate-checks.json');asgi=read(DEST/'changed-path-asgi-recheck.json')
    eligibility=read(DEST/'eligibility-summary.json')
    assert asgi['passed'] and all(checks['checks'].values())
    verification={'at_kst':at,'protected_originals':preserved,'frontend_files_unchanged':len(front),
        'unit_test_result_reused':{'tests':32,'failures':0,'errors':0,
            'modules':['test_catalog_exercise_scope','test_style_visible_scope','test_expanded_observation_ledger',
                'test_style_expanded_source','test_visible_admission_guard','test_style_reobservation_revision'],
            'note':'Executed earlier in this task; the five prior revision-compatibility tests are included, not extra'},
        'artifact_checks':checks['checks'],
        'new_ASGI':{'passed':True,'checks':len(asgi['checks']),'sha256':sha(DEST/'changed-path-asgi-recheck.json'),
            'scope':asgi['scope'],'real_Redis_or_browser':False},
        'first_ASGI_failure_preserved':{'sha256':sha(DEST/'changed-path-asgi.json'),
            'reason':'Test idempotency key shorter than API minimum 16; corrected request, no app change'},
        'previous_ASGI_97_reused':previous['verification_sha256'],
        'real_operating_readonly_checks':live,'production_writes':0,'new_human_reviews':0,
        'prior_failures_preserved':True,'new_frontend_tests_or_build':False}
    save(DEST/'verification-summary.json',verification)
    demo={}
    for name,c in asgi['cases'].items():
        fields=('item_id','name','slot','price','delta_price','set_total_price')
        demo[name]={'set_number':c['set_number'],'initial':[{k:v for k,v in x.items() if k in fields} for x in c['initial']],
            'swaps':[{k:v for k,v in x.items() if k in fields} for x in c['swaps']],
            'final':[{k:v for k,v in x.items() if k in fields} for x in c['final']],
            'total':c['total'],'remaining':c['remaining'],'operating_demo':False,
            'live_seller_price_verified':False,'human_selection':False}
    summary={'at_kst':at,'status':'isolated_work_done_with_holds_full_price_prerequisite_blocks_release',
        'eligibility':eligibility,'prices':price,'labels':{**label,'reused_published':checks['base_labels'],
            'reused_prior_candidates':checks['retained_prior_candidates'],'combined_candidate':checks['combined_isolated_labels'],
            'remaining_single_without_admitted_label':961},
        'cost_is_token_price_calculation_not_invoice':True,
        'operating':{'observed_at':after['at'],'backend_source':after['source_sha_expected'],'catalog':after['catalog'],
            'label_count':after['label_count'],'label_sha256':after['label_sha256'],'style_policy':after['style_policy'],
            'style_bonus':after['style_bonus'],'outfit_policy':after['outfit_policy'],
            'redis_ping':after['real_redis_ping'],'sqlite_integrity':after['database']['integrity'],
            'ledger_before':before['used'],'ledger_after':after['used'],'new_publication':0,'new_deployments':0,
            'customer_url':'https://frontend-production-4a46f225.up.railway.app/'},
        'isolated_demo_results':demo,'new_live_demo':None,'customer_provider_calls_this_task':0,
        'local_services_changed':False,'frontend_changed':False,'AI_operating_limits_changed':False,
        'same_scope_approval_requested_again':False,'deploy_approved_conditionally':True,
        'missing_condition':'per-product current permitted full price and sale state source',
        'not_verified':['current seller price for 9698 products','overall style accuracy or satisfaction',
            'candidate operating HTTPS workflows','candidate real Redis and independent browser restore',
            '12/11 presentation readiness after 12/10 cache expiry']}
    save(DEST/'final-summary.json',summary)
    artifact={p.name:sha(p) for p in ARTIFACTS.iterdir() if p.is_file()}
    rollback={**previous['rollback'],'order':['api-gateway','search-engine','rec-models'],
        'pre_deploy_readback_required':True,'runtime_last_readonly_confirmation':after['at']}
    manifest={'schema':'catalog-maintenance-expanded-backend-candidate-v4','at_kst':at,
        'status':'unpublished_not_uploaded_not_deployed','user_approval_basis':'2026-12-09 message: full-price completion and compatibility required; no repeated same-scope approval',
        'scope_amendment_sha256':sha(DEST/'scope-amendment.json'),
        'publication_prerequisites_met':False,'blockers':[summary['missing_condition']],
        'git_HEAD':head,'source_commit':None,'source_bundle_sha256':source['content_sha256'],
        'catalog':CATALOG_VERSION,'catalog_manifest_sha256':sha(DATA/'index'/CATALOG_VERSION/'manifest.json'),
        'candidate_artifact_sha256':artifact,'eligibility_policy':eligibility['policy_version'],
        'source_observation_contracts':[m.VERSION for m in (observation_local,observation_local_simple,observation_scoped)],
        'admission_guard':label['admission_guard'],'policy':previous['policy'],
        'release_receipt':None,'release_SHA':None,'new_image_digests':None,
        'candidate_labels':checks['combined_isolated_labels'],'candidate_service':checks['items'],
        'prices_complete':False,'railway':{**previous['railway'],'roles':['rec-models','search-engine','api-gateway'],
            'remote_build_started':False,'frontend_build_or_deploy':False},'rollback':rollback,
        'verification_sha256':sha(DEST/'verification-summary.json'),'summary_sha256':sha(DEST/'final-summary.json'),
        'prior_candidate_sha256':sha(PRIOR/'deployment-manifest.json'),
        'old_candidate_unchanged':sha(PRIOR/'deployment-manifest.json')=='a60a85f7280026e1a3371418345cd609eaad965b1d642653fc39e53c412b3bac',
        'label_ledger_backup_sha256':sha(DEST/'ledger-after.sqlite3'),
        'next_gate':'permitted full-price source -> validate all IDs/options/units/status -> publish metadata -> rec/search/gateway -> actual HTTPS/Redis/SQLite independent-browser flows',
        'operating_customer_data_preserved':True,'paid_labeling_run_finished_no_active_process':True}
    assert manifest['old_candidate_unchanged']
    save(DEST/'deployment-manifest.json',manifest)
    save(DEST/'final-checkpoint.json',{'at_kst':at,'manifest_sha256':sha(DEST/'deployment-manifest.json'),
        'source_bundle_sha256':source['content_sha256'],'ledger_backup_sha256':sha(DEST/'ledger-after.sqlite3'),
        'active_generation_process':False,'new_operating_publication':0})
    print(__import__('json').dumps({'manifest_sha256':sha(DEST/'deployment-manifest.json'),
        'source_bundle_sha256':source['content_sha256'],'frontend_unchanged':len(front),'status':summary['status']}))


if __name__=='__main__':main()
