"""Approved three-role release; stage old/new data, then activate in order."""
import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
from .railway_release import *
from .recovery_publish import RELEASE,APPROVAL
from .expanded_audit import DEST as PRIOR

OLD_RELEASE=ROOT/'output/catalog-label-release-20261203/release-data'
OLD_PREFIX='/app/release-data/full-label-release/'
NEW_PREFIX='/app/release-data/catalog-maintenance-r5/'
STAGE=ROOT/'tmp/catalog-maintenance-20261209-r5/approved-backend'
NEW_SOURCE=('common/style_artifact.py','common/style_target_observation.py','common/style_garment_contract.py',
    'common/style_evidence_contract.py','common/style_feature_notes.py','common/style_recovery_source.py')
GIT='/Users/ga-eun/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/fallback/git'


def protected(rows,volumes):
    before=read(DEST/'predeploy.json');assert volumes==before['volumes'],'volume identity changed'
    for role in set(rows)-set(ROLES):assert rows[role]==before['services'][role],role+' not a deployment target'


def active_values(role):
    receipt=read(DEST/'publication-receipt.json');hs=receipt['artifacts']
    values={'DATA_DIR':NEW_PREFIX+'catalog','SEARCH_COLOR_REVIEW_PATH':NEW_PREFIX+'search-color-release.json',
        'SEARCH_COLOR_SHA256':hs['search-color-release.json'],'PRODUCT_PRESENTATION_PATH':NEW_PREFIX+'product-presentation-release.json',
        'PRODUCT_PRESENTATION_SHA256':hs['product-presentation-release.json']}
    if role!='search-engine':values.update(STYLE_LABEL_PATH=NEW_PREFIX+'style-label-release.json',
        STYLE_LABEL_SHA256=hs['style-label-release.json'],STYLE_LABEL_VERSION=receipt['label_version'])
    return values


def check_settings(role,rows):
    expected=frozen(role)
    if (DEST/('activated-'+role+'.json')).exists():expected.update(active_values(role))
    assert variables(role,rows)==expected,role+' unexpected settings change'


def stage():
    assert not STAGE.exists(),'existing stage preserved'
    receipt=read(DEST/'publication-receipt.json')
    inventory=read(PRIOR/'backend-source-inventory.json');files={};STAGE.mkdir(parents=True)
    for name in sorted(set(inventory['files'])|set(NEW_SOURCE)):
        p=(PRIOR/'backend-source-candidate'/name) if name=='.dockerignore' else ROOT/name
        if name not in NEW_SOURCE:assert sha(p)==inventory['files'][name],name+' changed outside approved candidate'
        dest=STAGE/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest);files[name]=sha(p)
    head=subprocess.check_output([GIT,'rev-parse','HEAD'],cwd=ROOT,text=True,env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}).strip()
    source={'git_head':head,'source_bundle_sha256':digest_files(files),'files':dict(files),
        'source_commit_matches_bundle':False,'approval':APPROVAL}
    save(DEST/'release-source.json',source)
    for folder,prefix in ((OLD_RELEASE,'release-data/full-label-release'),(RELEASE,'release-data/catalog-maintenance-r5')):
        expected=read(folder.parent/'publication-receipt.json')['artifacts']
        for name,h in expected.items():
            p=folder/name;assert sha(p)==h
            dest=STAGE/prefix/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
            files[prefix+'/'+name]=h
    save(STAGE/'release-data/source-manifest.json',source)
    files['release-data/source-manifest.json']=sha(STAGE/'release-data/source-manifest.json')
    assert not any(any(s in p.lower() for s in ('.env','.sqlite','-wal','-shm','frontend/','node_modules','backup')) for p in files)
    assert {p.relative_to(STAGE).as_posix():sha(p) for p in STAGE.rglob('*') if p.is_file()}==files
    save(DEST/'transfer-inventory.json',{'destination_project':railway.PROJECT,'environment':railway.ENVIRONMENT,
        'files':files,'source_bundle_sha256':source['source_bundle_sha256'],'source_git_head':head,
        'secrets_users_backups_whole_experiment_directories':False})
    save(DEST/'release-manifest.json',{'approval':APPROVAL,'source_git_head':head,
        'source_bundle_sha256':source['source_bundle_sha256'],'catalog':receipt['catalog'],
        'policy':'style-v2-20261130-r2','outfit_policy':'complete-first-v1','bonus':.02,
        'labels':receipt['label_count'],'label_release_sha256':receipt['label_release_sha256'],
        'artifacts':receipt['artifacts'],'state':'staged_not_uploaded','images':{},
        'frontend_unchanged':read(DEST/'predeploy.json')['assets'],
        'rollback_services':read(DEST/'predeploy.json')['services'],'rollback_order':list(reversed(ROLES)),
        'full_price_refresh':False,'local_services_changed':False})
    print(json.dumps({'staged_files':len(files),'source_bundle_sha256':source['source_bundle_sha256'],
        'bytes':sum(p.stat().st_size for p in STAGE.rglob('*') if p.is_file())}))


def digest_files(files):return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def update_manifest(value):
    path=DEST/'release-manifest.json'
    history=DEST/'release-manifest-history'/('manifest-'+sha(path)+'.json')
    if not history.exists():save(history,read(path))
    temp=path.with_suffix('.next.json')
    save(temp,value);temp.replace(path)


def freeze():
    assert not (DEST/'deploy-freeze.json').exists()
    rows,volumes=service_rows();protected(rows,volumes)
    before=read(DEST/'predeploy.json');assert rows==before['services']
    for role in ROLES:check_settings(role,rows)
    deploy=before['deployments']['api-gateway']['meta']
    config=deploy['serviceManifest']['deploy']
    assert config['numReplicas']==1 and sum(x['numReplicas'] for x in config['multiRegionConfig'].values())==1
    assert deploy['volumeMounts']==['/state']
    result=remote(rows['api-gateway']['instance'],'''import os,json,sqlite3,hashlib,shutil
from pathlib import Path
p=Path(os.environ['ACCOUNT_DB_PATH']);out=Path('/state/customer-backups/pre-maintenance-r5-20261209.sqlite3')
assert not out.exists();out.parent.mkdir(exist_ok=True)
a=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True);b=sqlite3.connect(out);a.backup(b)
assert b.execute('pragma integrity_check').fetchone()[0]=='ok';b.close();a.close();os.chmod(out,0o600)
print(json.dumps({'backup':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
 'method':'SQLite Connection.backup includes committed WAL state','free_bytes':shutil.disk_usage('/state').free,
 'user_data_deleted':False}))
''')
    save(DEST/'deploy-freeze.json',{'at_kst':now(),'services':rows,'volumes':volumes,'storage':result})
    print({'frozen':True,'consistent_sqlite_backup':True,'frontend_changed':False})


def record_publication():
    rows,volumes=service_rows();protected(rows,volumes)
    receipt=read(DEST/'publication-receipt.json')
    path=RELEASE/'catalog/index'/receipt['catalog']/'manifest.json'
    body=path.read_bytes();key='runs/'+read(path)['run_id']+'/manifest.json'
    result=remote(rows['api-gateway']['instance'],'''import json,hashlib,base64
from common.object_store import ObjectStore
s=ObjectStore();body=base64.b64decode(BODY);key=KEY
existing=s.head(key)
if existing is None:s.put(key,body,'application/json')
assert s.get(key)==body
print(json.dumps({'object_key':key,'sha256':hashlib.sha256(body).hexdigest(),
 'created_new':existing is None,'image_objects_changed':False,'catalog_pointer_changed':False}))
'''.replace('BODY',repr(base64.b64encode(body).decode())).replace('KEY',repr(key)))
    save(DEST/'publication-object-readback.json',result)
    print({'publication_metadata_recorded':True,'images_or_pointer_changed':False})


def build(role):
    assert role in ROLES and (DEST/'deploy-freeze.json').exists()
    marker=DEST/('build-'+role+'.json');assert not marker.exists(),'already submitted: read status'
    rows,volumes=service_rows();protected(rows,volumes);check_settings(role,rows)
    before=read(DEST/'predeploy.json')['services'][role]
    if rows[role]!=before:
        retry=read(DEST/'snapshot-retry-authorization.json')
        assert role=='rec-models' and rows[role]['status']=='FAILED' and rows[role]['image'] is None
        assert rows[role]['deployment']==retry['failed_deployment'] and retry['max_additional_upload_attempts']==1
    if ROLES.index(role)>0:assert read(DEST/('ready-prepare-'+ROLES[ROLES.index(role)-1]+'.json'))['passed']
    inv=read(DEST/'transfer-inventory.json')
    assert {p.relative_to(STAGE).as_posix():sha(p) for p in STAGE.rglob('*') if p.is_file()}==inv['files']
    assert read(DEST/'predeploy.json')['deployments'][role]['meta']['serviceManifest']['build']['dockerfilePath']=='infra/railway/backend-quality.Dockerfile'
    save(marker,{'at_kst':now(),'before':rows[role],'effect':'remote build AND operating container replacement; old catalog remains until activation'})
    arguments=['up',str(STAGE),'--path-as-root','--no-gitignore','--project',railway.PROJECT,
        '--environment',railway.ENVIRONMENT,'--service',rows[role]['service'],'--detach','--json',
        '--message','Approved label/eligibility maintenance '+inv['source_bundle_sha256'][:12]]
    started=__import__('time').monotonic()
    result=subprocess.run([str(railway.CLI),*arguments],cwd=ROOT,capture_output=True,text=True)
    response=result.stdout+'\n'+result.stderr
    for k,v in frozen(role).items():
        if len(v)>7 and any(w in k.upper() for w in ('PASSWORD','TOKEN','SECRET','KEY','URL')):response=response.replace(v,'[redacted]')
    save(DEST/('submission-'+role+'.json'),{'at_kst':now(),'response':response,'exit_code':result.returncode,
        'elapsed_seconds':__import__('time').monotonic()-started})
    assert result.returncode==0,'read preserved submission and actual status; do not blindly resubmit'
    print({'submitted':role})


def verify(role,active=False):
    rows,volumes=service_rows();protected(rows,volumes);check_settings(role,rows)
    row=rows[role];assert row['status']=='SUCCESS' and row['image']!=read(DEST/'predeploy.json')['services'][role]['image']
    result=runtime(role,row);receipt=read(DEST/'publication-receipt.json')
    expected=receipt['catalog'] if active else 'v20261203-1935'
    assert result['catalog']==result['health']['catalog_version']==expected
    assert result['count']==(9705 if active else 9680)
    if role!='search-engine':assert result['labels']==(receipt['label_count'] if active else 8306)
    if role=='api-gateway':assert result['outfit_policy']=='complete-first-v1'
    if active:assert result['manifest_sha256']==receipt['catalog_manifest_sha256']
    inventory=read(DEST/'transfer-inventory.json')
    expected_files={k:v for k,v in inventory.get('runtime_files',inventory['files']).items()
        if k.startswith(('api_gateway/','search_engine/','rec_models/','common/','persona/','release-data/'))}
    hashes=remote(row['instance'],'''import json,hashlib
from pathlib import Path
print(json.dumps({n:hashlib.sha256(Path('/app',n).read_bytes()).hexdigest() for n in NAMES}))
'''.replace('NAMES',repr(list(expected_files))))
    assert hashes==expected_files,'runtime_file_hash_mismatch'
    save(DEST/(('ready-active-' if active else 'ready-prepare-')+role+'.json'),{'at_kst':now(),'passed':True,'service':row,'runtime':result,'file_count':len(hashes)})
    manifest=read(DEST/'release-manifest.json');manifest['images'][role]=row;manifest['state']='activation_in_progress' if active else 'preparing_old_catalog'
    update_manifest(manifest)
    print({'verified':role,'active':active,'catalog':expected,'image':row['image']})


def activate(role):
    assert role in ROLES and all(read(DEST/('ready-prepare-'+r+'.json'))['passed'] for r in ROLES)
    marker=DEST/('activated-'+role+'.json');assert not marker.exists()
    rows,volumes=service_rows();protected(rows,volumes);check_settings(role,rows)
    if ROLES.index(role)>0:assert read(DEST/('ready-active-'+ROLES[ROLES.index(role)-1]+'.json'))['passed']
    values=active_values(role)
    admission=remote(rows[role]['instance'],'''import os,json
os.environ.update(VALUES)
from common.catalog import Catalog
from common.style_policy import StyleStore
c=Catalog(os.environ['DATA_DIR']);s=StyleStore(c) if ROLE!='search-engine' else None
print(json.dumps({'catalog':c.version,'count':len(c.items),'labels':len(s.labels) if s else None}))
'''.replace('VALUES',repr(values)).replace('ROLE',repr(role)))
    receipt=read(DEST/'publication-receipt.json');assert admission['catalog']==receipt['catalog'] and admission['count']==9705
    if role!='search-engine':assert admission['labels']==receipt['label_count']
    save(DEST/('release-admission-'+role+'.json'),admission)
    railway.api('mutation($input:VariableCollectionUpsertInput!){variableCollectionUpsert(input:$input)}',{'input':{
        'projectId':railway.PROJECT,'environmentId':railway.ENVIRONMENT,'serviceId':rows[role]['service'],
        'variables':values,'replace':False,'skipDeploys':True}})
    save(marker,{'at_kst':now(),'settings':values,'before':rows[role]});check_settings(role,rows)
    answer=railway.api('mutation($service:String!,$environment:String!){serviceInstanceRedeploy(serviceId:$service,environmentId:$environment)}',
        {'service':rows[role]['service'],'environment':railway.ENVIRONMENT})
    save(DEST/('activation-submission-'+role+'.json'),answer);print({'activation_submitted':role})


def rollback(role):
    rows,volumes=service_rows();protected(rows,volumes);original=frozen(role);current=variables(role,rows)
    assert not set(current)-set(original),'unexpected keys: inspect before rollback'
    values={k:v for k,v in original.items() if current.get(k)!=v}
    if values:railway.api('mutation($input:VariableCollectionUpsertInput!){variableCollectionUpsert(input:$input)}',{'input':{
        'projectId':railway.PROJECT,'environmentId':railway.ENVIRONMENT,'serviceId':rows[role]['service'],
        'variables':values,'replace':False,'skipDeploys':True}})
    assert variables(role,rows)==original
    before=read(DEST/'predeploy.json')['services'][role]
    result=railway.api('mutation($id:String!){deploymentRedeploy(id:$id,usePreviousImageTag:true){id status}}',{'id':before['deployment']})
    save(DEST/('rollback-'+role+'.json'),{'at_kst':now(),'result':result,'expected_image':before['image'],'data_deleted':False})
    print({'restoring':role,'expected_image':before['image']})


if __name__=='__main__':
    compact=STAGE.with_name('approved-backend-compact')
    if compact.exists():STAGE=compact
    p=argparse.ArgumentParser();p.add_argument('action',choices=('stage','freeze','record_publication','build','verify','activate','rollback','status'))
    p.add_argument('--role',choices=ROLES);p.add_argument('--active',action='store_true');a=p.parse_args()
    if a.action=='status':
        rows,volumes=service_rows();protected(rows,volumes)
        print({k:{n:rows[k][n] for n in ('status','deployment','image')} for k in ROLES})
    elif a.action=='verify':verify(a.role,a.active)
    elif a.action in ('build','activate','rollback'):globals()[a.action](a.role)
    else:globals()[a.action]()
