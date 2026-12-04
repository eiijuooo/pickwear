"""Physically bind the new isolated candidate. No publication or deployment here."""
import hashlib
import json
import subprocess
import tarfile
from datetime import datetime,timezone
from common.style_artifact import digest
from common.style_policy import policy
from .final_baseline import OUT,PREVIOUS
from .paths import ROOT,read,save,sha
from .release_manifest import ARCHIVE_PATHS,ROLES
from .release_publish import immutable_data,validate_local
from .stack import docker,NAME,STATE

EVIDENCE=('baseline','http','boundaries','browser','hub-check','image-readiness','keyword-image-readiness',
          'customer-live','expansion-plan','local-catalog-transition','final-build-smoke')
SOURCES=('common','api_gateway','search_engine','rec_models')


def record(path):
    return {'path':str(path.relative_to(ROOT)).replace('\\','/'),'sha256':sha(path)}


def unchanged_operating(start,finish,usage):
    checks={key:start[key]==finish[key] for key in ('local_images','railway_services','railway_volumes')}
    for env in ('local3000','railway'):
        checks['assets_'+env]=start['environments'][env]==finish['environments'][env]
    for role in ('api-gateway','search-engine'):
        checks[role+'_configuration']=start[role]['configuration']==finish[role]['configuration']
        for kind in ('embedding','generation'):
            checks[role+'_'+kind]=finish[role]['used'][kind]-start[role]['used'][kind]==usage['delta'][kind]
    if not all(checks.values()):raise ValueError('operating_preservation_mismatch:'+str(checks))
    return checks


def source_binding(head):
    built=read(OUT/'build-inputs.json')
    for path,expected in built['files'].items():
        committed=subprocess.check_output(['git','show',head+':'+path],cwd=ROOT)
        if sha(ROOT/path)!=expected or hashlib.sha256(committed).hexdigest()!=expected:
            raise ValueError('built_source_drift:'+path)
    actual={r:docker('inspect',NAME+'-'+r,'--format','{{.Image}}') for r in ROLES}
    for role,image in actual.items():
        if image!=built['images']['frontend' if role=='frontend' else 'backend']:
            raise ValueError('running_image_drift:'+role)
    paths={k:v for k,v in built['files'].items() if k.split('/')[0] in SOURCES and k.endswith('.py')}
    code="import json,sys,hashlib;from pathlib import Path;v=json.load(sys.stdin);print(json.dumps({p:hashlib.sha256(Path('/app',p).read_bytes()).hexdigest() for p in v}))"
    for role in ('rec','search','gateway'):
        if json.loads(docker('exec','-i',NAME+'-'+role,'python','-c',code,data=json.dumps(paths)))!=paths:
            raise ValueError('actual_role_source_drift:'+role)
    return actual,built


def candidate_manifest():
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    start,finish=[read(OUT/('runtime-'+x+'.json')) for x in ('start','finish')]
    baseline=read(OUT/'baseline.json');usage=read(OUT/'customer-live.json')
    changed=[p for p,h in baseline['preserved_files'].items() if not (ROOT/p).exists() or sha(ROOT/p)!=h]
    if changed:raise ValueError('historical_evidence_changed:'+str(changed))
    preserved=unchanged_operating(start,finish,usage)
    active,built=source_binding(head)
    artifact=read(OUT/'real-label-candidate.json');store=validate_local(OUT/'real-label-candidate.json')
    if sha(OUT/'real-label-candidate.json')!=sha(PREVIOUS/'real-label-candidate.json'):
        raise ValueError('unexpected_observation_change')
    transition=read(OUT/'local-catalog-transition.json')
    for name,info in transition['source_files'].items():
        if sha(ROOT/transition['source_snapshot']/name)!=info['sha256']:raise ValueError('catalog_file_changed:'+name)
    evidence={}
    for name in EVIDENCE:
        path=OUT/(name+'.json');data=read(path);checks=data.get('checks',[])
        evidence[name]={**record(path),'passed':sum(c['passed'] for c in checks),'total':len(checks)}
        if any(not c['passed'] for c in checks):raise ValueError('candidate_check_failed:'+name)
    for name in ('backend-tests.txt','combined-injection-test.txt','publication-tests.txt','types.txt'):
        evidence[name]=record(OUT/name)
    from .review_data import build
    human=build()['human']
    archive=OUT/'deploy-source.tar'
    paths=ARCHIVE_PATHS+[p.name for p in ROOT.glob('requirements-*.txt')]
    subprocess.run(['git','archive','--format=tar','--output='+str(archive),head,'--',*paths],cwd=ROOT,check=True)
    with tarfile.open(archive) as stream:
        names=stream.getnames()
        if any('/.env' in p or p.startswith(('data/','output/','tmp/','.git/')) for p in names):
            raise ValueError('forbidden_source_archive_content')
    catalog_manifest=STATE/'index'/artifact['catalog_version']/'manifest.json'
    manifest={'manifest_version':2,'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'source_sha':head,'branch':'codex/v1-style-integration-20261130',
        'status':'pending_representative_review_and_exact_version_approval',
        'operating_deployment_performed':False,'published_label_count':0,
        'previous_candidate':record(PREVIOUS/'deployment-manifest.json'),
        'candidate_urls':{'customer':'http://127.0.0.1:19701/','review':'http://127.0.0.1:19700/'},
        'roles':{long:{'candidate_image_digest':active[short],
            'dockerfile':'infra/railway/'+('frontend' if short=='frontend' else 'backend')+'.Dockerfile',
            'role':long,'rollback':finish['railway_services'][long]} for short,long in ROLES.items()},
        'role_scope':{'rec-models':'style score, recommendation and outfit candidates',
            'api-gateway':'profile/CAS, rerank, outfit/swap guards, applied scope',
            'search-engine':'input/negation, strict conditions, vector-preserving fallback; does not rank by style labels',
            'frontend':'server-confirmed scope, exclusion summary, unsupported selection control'},
        'frontend':finish['environments']['candidate19701'],'build_args':{'VITE_STYLE_V2':'1'},
        'build_inputs':record(OUT/'build-inputs.json'),
        'catalog':{'version':artifact['catalog_version'],'manifest_file_sha256':sha(catalog_manifest),
            'manifest_content_sha256':digest(read(catalog_manifest)),'items':10246,
            'files':transition['source_files']},
        'policy':{'version':policy()['version'],'file_sha256':sha(ROOT/'persona/style_registry.json'),
            'content_sha256':digest(policy()),'ranking_bonus':.02,'scope':'limited comparison; not validated across seven styles'},
        'search_condition_contract':'color-intent-v1',
        'labels':{**record(OUT/'real-label-candidate.json'),'file_sha256':sha(OUT/'real-label-candidate.json'),
            'version':artifact['label_version'],'effective_version':store.label_version,
            'immutable_evidence_sha256':digest(immutable_data(artifact)),'scope':artifact['scope'],
            'candidate_count':9,'style_positive':7,'neutral':2,'held_item_ids':sorted(artifact['held']),
            'coverage':store.support_counts(),'approved':False,'human_reviewed':human['reviewed'],
            'minimal':'direct evidence zero in current partial labels; disabled for new selection; not catalog-wide absence'},
        'publication_plan':record(OUT/'publication-plan.json'),
        'release_sha256':None,'publication_receipt':None,
        'release_metadata_note':'intentionally unpublished; final_publish creates separate receipt and release-manifest after explicit approval',
        'approval_bundle':{'required_representative_cards':read(OUT/'publication-plan.json')['required_representatives'],
            'human':human,'candidate_scope':'these nine item IDs only; remaining unclassified; held never promoted',
            'local_existing_v25_snapshot_transition':record(OUT/'local-catalog-transition.json'),
            'target_environments':['local3000','Railway production'],'no_label_expansion_in_this_release':True},
        'settings':{'staging':{'STYLE_V2_ENABLED':'0','STYLE_RUNTIME':'production','STYLE_ALLOW_FIXTURE':'0','STYLE_ALLOW_REVIEW':'0'},
            'activate_only_after_alignment':{'STYLE_V2_ENABLED':'1','STYLE_RANK_BONUS':'.02',
                'STYLE_LABEL_VERSION':'ai-v5-partial-20261130-release1','STYLE_LABEL_PATH':'/state/styles/ai-v5-partial-20261130-release1.json',
                'STYLE_LABEL_SHA256':'publication-receipt.release_sha256; never candidate hash'}},
        'deployment_order':['rec-models','search-engine','api-gateway','frontend'],
        'activation_gate':'published artifact + policy + v25 loaded on consumers; search strict-condition health; expose new frontend last',
        'rollback_order':['frontend','api-gateway','search-engine','rec-models'],
        'rollback':{'frontend':'exact prior digest; VITE_STYLE_V2 is build time, not a runtime switch',
            'Railway':'disable new mode; restore prior images/settings, keep existing v25 pointer and all state',
            'local':'restore prior frontend; disable mode; restore saved v19 pointer before old backend images if reverting catalog too',
            'preserve':['user profiles','Redis/MinIO volumes','AI ledger/caches/caps','authentication','v19/v25 snapshots']},
        'ct':'shared module impact only; keep CT_RUN_EVAL=0; no CT deployment/evaluation',
        'source_archive':{**record(archive),'files':len(names),'contains_secrets_or_data':False},
        'evidence':evidence,'historical_smoke':{name:record(PREVIOUS/(name+'.json')) for name in ('final-smoke-first','final-smoke')},
        'historical_failure':'first 8/9 and rerun 9/9 preserved; Redis timeout root cause unresolved',
        'this_task_setup_failures':{name:record(OUT/(name+'.json')) for name in ('hub-check-first','final-build-smoke-first')},
        'setup_resolution':'old hub process restarted on same port; missing isolated image objects copied from existing local store; no operating repair claimed',
        'preservation':{'old_files':len(baseline['preserved_files']),'changed_old_files':changed,**preserved},
        'usage':{'search':{'embedding':usage['delta']['embedding'],'generation':usage['delta']['generation'],
            'before':usage['before']['used'],'after':usage['after']['used'],'token_cost_estimate_usd':.00010485,
            'scope':'current Railway real A4; candidate success branch is isolated injected-provider verification'},
            'labeling':read(OUT/'expansion-plan.json')['existing_ledger']},
        'operating_baseline':{'observed_at_utc':finish['observed_at_utc'],'local_images':finish['local_images'],
            'environments':finish['environments'],'volumes':finish['railway_volumes']}}
    save(OUT/'deployment-manifest.json',manifest)
    print({'source':head,'candidate_labels':9,'published':0,'source_files':len(built['files']),
        'old_files_preserved':len(baseline['preserved_files']),'images':active})


def release_manifest():
    """Called only by explicit local publication, never by candidate preparation."""
    candidate=read(OUT/'deployment-manifest.json');receipt=read(OUT/'publication-receipt.json')
    path=OUT/(receipt['release_version']+'.json');released=read(path)
    if (receipt['source_sha']!=candidate['source_sha'] or receipt['candidate_sha256']!=candidate['labels']['file_sha256']
            or sha(path)!=receipt['release_sha256'] or not receipt.get('approval_ref')):
        raise ValueError('release_receipt_identity_mismatch')
    if digest(immutable_data(released))!=candidate['labels']['immutable_evidence_sha256']:
        raise ValueError('observation_changed_during_publication')
    store=validate_local(path)
    fixed={**candidate,'status':'local_artifact_published_not_deployed',
        'candidate_manifest':record(OUT/'deployment-manifest.json'),'publication_receipt':record(OUT/'publication-receipt.json'),
        'release_sha256':sha(path),'published_label_count':len(store.labels),
        'labels':{**candidate['labels'],**record(path),'file_sha256':sha(path),'approved':True,
            'version':released['label_version'],'effective_version':store.label_version,'scope':released['scope'],
            'human_reviewed':sum(x['human_status']=='reviewed' for x in released['items'].values())}}
    fixed['settings']['activate_only_after_alignment']['STYLE_LABEL_SHA256']=sha(path)
    target=OUT/'release-manifest.json'
    if target.exists() and read(target)!=fixed:raise ValueError('immutable_release_manifest_already_exists')
    save(target,fixed)


if __name__=='__main__':candidate_manifest()
