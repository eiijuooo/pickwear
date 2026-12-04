"""Record the user's 2026-12-03 explicit full-run approval, never publish labels."""
from datetime import datetime,timezone
import hashlib
import json
import subprocess
from common.style_artifact import digest
from tools.style_integration.observation import schema,prompt
from .paths import ROOT,OUT,read,save,sha
from .label_run import approved

APPROVED_SOURCE='6a43cda7be0660f50b9bc2dbb6f6f269570af4fe'
APPROVED_QUEUE='e3ba92c5dda188e25321e9fb193c31d976aad9d8daa485dad815a8321eb5a417'
APPROVED_PLAN='b438eaeadc73d5c9cca8334c7b048afa5c4a5777a6a2db2b9dfeff921452613e'
APPROVAL_REFERENCE='2026-12-03 user: 무료 정제·검수 결과를 바탕으로 ... 유료 전수 라벨링 실행을 승인한다'


def main():
    plan=read(OUT/'labeling-plan.json');queue=[json.loads(s) for s in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()]
    assert sha(OUT/'label-queue.jsonl')==APPROVED_QUEUE and digest(plan)==APPROVED_PLAN
    assert len(queue)==9646 and len({q['item_id'] for q in queue})==9646
    for history in (plan['history'],plan['earlier_separate_experiment']):
        assert sha(ROOT/history['path'])==history['sha256']
    now=datetime.now(timezone.utc).isoformat();folder=OUT/'full-labeling';folder.mkdir(exist_ok=True)
    approval={'approved':True,'approval_reference':APPROVAL_REFERENCE,'recorded_at':now,
        'approved_source':APPROVED_SOURCE,'plan_sha256':APPROVED_PLAN,'queue_sha256':APPROVED_QUEUE,
        'limits':plan['limits'],'first_50_in_total':True,'operating_publication_approved':False,
        'operating_deployment_approved':False,'failed_job_retries_approved':False}
    approved(plan,approval,APPROVED_QUEUE)
    destination=folder/'approval.json'
    if destination.exists():
        old=read(destination);assert old['plan_sha256']==APPROVED_PLAN and old['limits']==plan['limits']
    else:save(destination,approval)
    sources=[p for p in (ROOT/'tools/catalog_final').rglob('*.py')]
    sources += [ROOT/'tools/style_integration/observation.py',ROOT/'common/style_policy.py',ROOT/'persona/style_policy_v2.json']
    sources=[p for p in sources if p.exists()]
    record={'recorded_at':now,'approved_source':APPROVED_SOURCE,
        'execution_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'execution_source_sha256':{p.relative_to(ROOT).as_posix():sha(p) for p in sources},
        'approval_file_sha256':sha(destination),'queue_file_sha256':APPROVED_QUEUE,'plan_sha256':APPROVED_PLAN,
        'schema_sha256':digest(schema()),'prompt_by_category_sha256':{c:hashlib.sha256(prompt(c).encode()).hexdigest() for c in sorted({q['category_l1'] for q in queue})},
        'model':plan['model'],'expected_model_version':plan['model_version'],'contract':plan['contract'],
        'policy_version':plan['policy_version'],'policy_sha256':plan['policy_sha256'],
        'original_history':plan['history'],'limits':plan['limits'],'new_generation_attempts':0,
        'publication':False,'production_changes':False}
    manifest=folder/'execution-manifest.json'
    if manifest.exists():raise RuntimeError('execution_manifest_already_fixed_do_not_overwrite')
    save(manifest,record)
    print(json.dumps({'approval':True,'jobs':len(queue),'manifest_sha256':sha(manifest),
        'queue_sha256':APPROVED_QUEUE,'provider_calls':0},ensure_ascii=False))


if __name__=='__main__':main()
