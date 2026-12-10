"""Consolidate existing evidence; stage only allowlisted backend source, never deploy."""
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/price-label-review-20261208'
SOURCE=ROOT/'output/catalog-label-release-20261203/release-data'
VERSION='price-label-maintenance-20261208-r1'
GIT_HEAD='bf611e36fec44140b0579e28362224bc9c00335f'
PRODUCTION_SOURCE='fa584bd262ed4f855f3a946814b2194415111319'
RUNTIME_CHANGE='common/catalog_admission.py'
CHANGED_FILES=(RUNTIME_CHANGE,'data_pipeline/price_catalog.py','data_pipeline/price_admission.py',
 'tests/test_price_eligibility_rebase.py','tests/test_price_label_lineage.py',
 'tools/catalog_maintenance_audit.py','tools/railway_mac_readiness.py','tools/price_label_candidate.py',
 'tools/price_candidate_regression.py','tools/price_review_finalize.py')
VISUAL_NOTES={
 '2477848':('바지 정면과 주름은 보이나 일반 앞섶선만으로 특정 숨김 여밈을 입증하지 못함.',
            '여밈 검증 보류 43개 중 이 항목도 유지. 다른 근거만으로 자동 재발행하지 않음.'),
 '3891611':('판매 상품은 보트넥 배색 상의인데 원응답 target은 함께 입은 반바지임.',
            '실제 대상 혼입 확인. 기존 원응답 보존·보류 유지. 새 관찰 또는 명시적 정정 근거 필요.'),
 '1804765':('회색 스웨트 팬츠의 뒷면과 여유 있는 윤곽은 보임.',
            '상의용 sweat_structure를 하의에 적용하는 규칙 범위가 미정. 규칙을 몰래 확장하지 않음.'),
 '1738717':('후디 뒷면 그래픽은 보이나 프레임 아래쪽이 잘려 전체 외형 확인이 제한됨.',
            '관찰 가능 특징과 전체 상품 판정은 분리. 부분 사진 보류 유지.'),
 '1753536':('아이보리 바지 허리·버튼 접사만 보이며 전체 다리 형태는 보이지 않음.',
            '전체 핏을 추정하지 않음. detail-only 보류 유지.'),
 '5328890':('골지 조직과 후드·단추가 함께 보이는 상의.',
            '후드 구조가 곧 스웨트 원단은 아님. knit/sweat 중복 관찰은 계약 경계 재검토 필요, 현 정책 보류 유지.')
}


def read(path):return json.loads(path.read_text(encoding='utf8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def csvsave(path,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main():
    now=datetime.now(timezone.utc).isoformat()
    guards=read(OUT/'source-integrity.json')
    preserved={p:sha(ROOT/p)==h for p,h in guards['inputs'].items()}
    frontend={p:sha(ROOT/p)==h for p,h in guards['frontend_source_sha256'].items()}
    assert all(preserved.values()) and all(frontend.values())
    audit=read(OUT/'audit-summary.json')
    holds={r['item_id']:r for r in read(OUT/'held-rechecks.json')}
    visual=[]
    for item,(seen,decision) in VISUAL_NOTES.items():
        original=holds[item]
        visual.append({'item_id':item,'observed_by':'assistant_visual_review_not_human',
          'human_reviewed':False,'image':f'output/catalog-final-20261203/full-labeling/inputs/{item}.image',
          'image_sha256':original['input_image_sha256'],'raw_sha256':original['raw_sha256'],
          'visible_evidence':seen,'decision_reason':decision,'old_state':original['old_state'],
          'new_state':'content_hold','newly_publishable':False,'rules_changed':False})
    save(OUT/'representative-review.json',{'at':now,'version':VERSION,'agent_visual_cases':6,
         'human_review_count':0,'newly_publishable':0,'rows':visual})
    with (OUT/'label-review.csv').open(encoding='utf-8-sig',newline='') as f:labels=list(csv.DictReader(f))
    for row in labels:
        row['agent_visual_recheck']=row['item_id'] in VISUAL_NOTES
        row['agent_note']=' / '.join(VISUAL_NOTES.get(row['item_id'],()))
    csvsave(OUT/'label-review-final.csv',labels)
    with (OUT/'price-changes.csv').open(encoding='utf-8-sig',newline='') as f:prices=list(csv.DictReader(f))
    observations={r['item_id']:r for r in read(OUT/'price-input/observations.json')['observations']}
    for row in prices:
        observation=observations.get(row['item_id'])
        row.update(candidate_included=False,options_verified=False,evidence_sha256='',reason='')
        if not observation:continue
        proof_path=OUT/'price-input'/(row['item_id']+'.json');proof=read(proof_path)
        row.update(checked_at=proof['observed_at'],sales_status=proof['availability'],
                   evidence_sha256=sha(proof_path),applied=False)
        if observation['status']=='verified':
            row.update(new_price=observation['price'],new_list_price=observation['list_price'],
                status='verified_money_changed' if int(row['previous_price'])!=observation['price'] else 'verified_money_unchanged',
                candidate_included=True)
        else:row.update(status='unconfirmed_previous_value_retained',reason=observation['reason'])
    assert len(prices)==9680
    csvsave(OUT/'price-changes-reviewed.csv',prices)
    inventory=read(SOURCE.parent/'transfer-inventory.json')
    stage=OUT/'backend-source-candidate';stage.mkdir()
    files={}
    prefixes=('api_gateway/','search_engine/','rec_models/','common/','persona/','ct_pipeline/','simulator/','evaluation/')
    exact={'requirements-m2.txt','requirements-m3.txt','requirements-m4.txt',
           'tools/import_bundle.py','tools/bundle_common.py','infra/railway/runtime.py','infra/railway/backend-quality.Dockerfile'}
    for name,expected in inventory['files'].items():
        if not (name.startswith(prefixes) or name in exact) or name.endswith('.gitkeep'):continue
        path=ROOT/name
        if name!=RUNTIME_CHANGE:assert sha(path)==expected,name
        dest=stage/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);files[name]=sha(dest)
    dockerignore='*\n'+''.join('!'+x+'\n!'+x+'/**\n' for x in
       ('common','api_gateway','search_engine','rec_models','persona','ct_pipeline','simulator','evaluation','tools','infra','release-data'))
    dockerignore+='!requirements-m2.txt\n!requirements-m3.txt\n!requirements-m4.txt\n'
    (stage/'.dockerignore').write_text(dockerignore)
    files['.dockerignore']=sha(stage/'.dockerignore')
    assert not any(any(x in n.lower() for x in ('.env','.sqlite','-wal','-shm','node_modules','frontend/','mac_preview','backup')) for n in files)
    source_hash=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    save(OUT/'backend-source-inventory.json',{'at':now,'base_production_source':PRODUCTION_SOURCE,
        'workspace_head':GIT_HEAD,'commit_created':False,'runtime_patch':[RUNTIME_CHANGE],
        'files':files,'content_sha256':source_hash,'uploaded':False,'secrets_users_backups_included':False})
    asgi=read(OUT/'price-candidate-asgi.json');assert asgi['passed']
    candidate=read(OUT/'price-candidate-verification.json')
    settings=read(OUT/'railway-current-public-settings.json')
    baseline=read(OUT/'railway-current-baseline.json')
    runtime=read(OUT/'railway-runtime-readonly.json')
    tests={'modules':['tests.test_price_label_lineage','tests.test_price_eligibility_rebase','tests.test_price_refresh',
                      'tests.test_style_observation_admission','tests.test_price_handoff'],
           'tests':38,'failures':0,'errors':0,'observed_execution_seconds':0.358,
           'source':'actual unittest output in this chat; temporary fixture files only'}
    summary={'at':now,'source_inputs_preserved':preserved,'frontend_files_preserved':len(frontend),
       'frontend_changes':0,'unit_tests':tests,'isolated_asgi':{'checks':len(asgi['checks']),'passed':asgi['passed'],
       'sqlite':'temporary real database','redis':'memory test adapter','AI':'saved success cache replay; zero provider',
       'not_operational_https':True,'first_failure':'test client omitted X-Catalog-Guard; 409 expected protection, harness header corrected; original result preserved'},
       'production_readonly':{'three_catalogs_agree':len({x['catalog'] for x in runtime['remote'].values()})==1,
          'redis_ping':{r:d['real_redis_ping'] for r,d in runtime['remote'].items()},
          'sqlite_integrity':runtime['remote']['api-gateway']['database']['integrity'],
          'new_candidate_live_checks':'not_run_before_approval'},
       'new_paid_label_calls':0,'new_customer_provider_calls':0,'new_human_reviews':0,'source_pack_uploaded':False}
    save(OUT/'verification-summary.json',summary)
    manifest={'schema':'price-label-deployment-candidate-v1','at':now,'status':'prepared_not_published_not_uploaded',
      'final_scope_confirmation_required':True,'workspace_head':GIT_HEAD,'source_commit':None,
      'source_bundle_sha256':source_hash,'source_inventory':'backend-source-inventory.json',
      'work_files':{p:sha(ROOT/p) for p in CHANGED_FILES},
      'catalog':candidate['catalog'],'catalog_manifest_sha256':candidate['catalog_manifest_sha256'],
      'candidate_artifacts':candidate['candidate_files'],'published_artifacts':None,'new_runtime_images':None,
      'price':{'products':9680,'attempted':5,'general_price_confirmed':4,'money_changed':1,'date_only':3,
        'coupon_only_retained':1,'unattempted':9675,'unconfirmed_total':9676,
        'sold_out_observed':['5110280'],'availability_does_not_mutate_eligibility':True},
      'labels':{'reused':8306,'new':0,'held':1374,'agent_visual_rechecks':6,'new_human_reviews':0},
      'policy':{'style':'style-v2-20261130-r2','bonus':0.02,'outfit':'complete-first-v1','style_v2_outfit_enabled':False},
      'railway':{'project_id':baseline['project_id'],'environment_id':baseline['environment_id'],
        'roles':['rec-models','search-engine','api-gateway'],'frontend_deploy':False,
        'build_command_effect':'railway up is production replacement, not build-only; must wait for scope confirmation'},
      'rollback':{'order':['api-gateway','search-engine','rec-models'],'services':baseline['services'],
                  'public_settings':settings['services'],'frontend_untouched':baseline['services']['frontend'],
                  'preserve':['accounts DB and WAL','closets','wishlist','user profiles','volumes','Redis','AI ledger','success caches']},
      'pending':['confirm limited 4-product price scope vs unsupported full price feed',
                 'approval metadata promotion and final release receipt',
                 'actual remote image build and digest readback',
                 'three-role runtime price/context checks and external account search/swap/save/independent browser',
                 'demo cache renew after real expiry within remaining existing customer quotas'],
      'explicit_nonchanges':['frontend','local services','local catalog pointers','style rules','AI limits','held labels'],
      'known_existing_policy_mismatch':{'item_id':'1685307','requested':'searchable full pack, excluded only from outfit',
          'actual':'existing eligibility r3 blocks service-wide; unchanged in price-only candidate; no silent restoration'}}
    save(OUT/'deployment-manifest.json',manifest)
    save(OUT/'maintenance-checkpoint-final.json',{'at':now,'web_auth':'confirmed_existing_project',
       'cli_auth':'confirmed','ssh_readonly':'confirmed','price_source':'five manual official product observations only',
       'new_provider_calls':0,'label_recheck':'complete unchanged 9680 partition','candidate':'built and locally checked',
       'deployed':False,'next':'final limited price scope confirmation; full feed unavailable',
       'supersedes':'maintenance-checkpoint.json'})
    print(json.dumps({'source_bundle_files':len(files),'source_bundle_sha256':source_hash,
       'price_rows':len(prices),'label_rows':len(labels),'new_labels':0,'frontend_unchanged':len(frontend),
       'manifest':str(OUT/'deployment-manifest.json')},ensure_ascii=False))


if __name__=='__main__':main()
