"""Agent screening overlay: preserved provider output, no invented human approval."""
from collections import Counter
from datetime import datetime,timezone,timedelta
import json
from .paths import OUT,read,save,sha
from common.style_artifact import digest

HOLDS={
 '1180665':{'kind':'target_contamination','features':['denim_structure','washed_surface'],
   'reason':'판매 대상은 검은 플리스 아우터다. 모델이 함께 입은 워싱 청바지의 구조·표면을 아우터 관찰에 포함했다.'},
 '1491139':{'kind':'target_contamination','features':['tshirt_structure','knit_structure'],
   'reason':'판매 대상은 흰색 열린 셔츠다. 안쪽 검은 니트 이너의 몸판·짜임을 같은 상의 관찰에 혼합했다.'},
 '1622534':{'kind':'visibility_overclaim','features':['regular_outline'],
   'reason':'허리와 포켓 접사만 있어 바지 전체 실루엣은 관찰 불가다. 일반 윤곽 present 및 중립 판정은 보류한다.'}}


def main():
    folder=OUT/'full-labeling';plan=read(OUT/'labeling-plan.json')
    queue=[json.loads(s) for s in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()][:50]
    records=[];candidates={};held={}
    for job in queue:
        path=folder/'receipts'/(job['job_sha256']+'.json');raw=read(path)
        validation=read(folder/'validation'/(job['job_sha256']+'.json'))
        assert raw['status']=='ok' and validation['valid'] and sha(folder/'inputs'/(job['item_id']+'.image'))==job['image']['sha256']
        issue=HOLDS.get(job['item_id']);row={'item_id':job['item_id'],'job_sha256':job['job_sha256'],
            'image_sha256':job['image']['sha256'],'raw_receipt_sha256':sha(path),
            'automatic_contract_valid':True,'human_reviewed':False,
            'agent_visual_screening':'content_hold' if issue else 'no_issue_found_in_limited_screening',
            'scope':'target identity and conspicuous feature errors; not every feature or accuracy measurement',
            **({'issue':issue} if issue else {})}
        records.append(row)
        if issue:held[job['item_id']]=row
        else:candidates[job['item_id']]={'item_id':job['item_id'],**validation['classification'],
            'observations':raw['value'],'binding':raw['binding'],'raw_receipt_sha256':sha(path),
            'human_status':'unreviewed','publication':'review_candidate','automatic_validation':'passed'}
    assert len(records)==50 and len(candidates)==47
    review={'at':datetime.now(timezone.utc).isoformat(),'plan_sha256':digest(plan),'queue_sha256':plan['queue_sha256'],
        'first_50_item_ids':[q['item_id'] for q in queue],'continue_within_existing_approval':False,
        'reason':'Repeated sales-target contamination and visibility overclaim; stop required by user instruction',
        'reviewer_kind':'agent_visual_screening_not_human','agent_screened_images':50,'human_reviewers':0,
        'new_human_judgments':0,'http_success':50,'json_success':50,'automatic_contract_valid':50,
        'automatic_states':dict(Counter(read(folder/'validation'/(q['job_sha256']+'.json'))['classification']['state'] for q in queue)),
        'content_hold':len(held),'provisional_after_screening':len(candidates),
        'provisional_states':dict(Counter(r['state'] for r in candidates.values())),
        'records':records,'all_observations_preserved':True,'all_new_publication':False,
        'boundary_notes':[{'item_id':'1391412','note':'워싱·앞 주름선의 경계는 별도 설명 검토 대상이며 자동으로 틀렸다고 확정하지 않음'},
            {'item_id':'1538592','note':'작은 체크와 지배적 장식 없음의 경계는 정책 의미 검토 대상; 무지로 새로 서술하지 않음'}]}
    save(folder/'pilot-review.json',review)
    save(folder/'quality-holds.json',held)
    save(folder/'provisional-labels.json',{'scope':'in_memory_counterfactual_only_not_publication_artifact',
        'approved':False,'items':candidates,'held':held,'policy':plan['policy_version'],
        'policy_sha256':plan['policy_sha256'],'new_source_records_unchanged':True})
    (folder/'STOP').write_text('Quality gate stopped after first 50; do not resend attempted jobs. See pilot-review.json.\n',encoding='utf8')
    run=next(read(p) for p in (folder/'runs').glob('*.json') if read(p)['pilot'])
    end=datetime.fromisoformat(run['finished_at']);rate=50/run['elapsed_seconds']*60
    metrics={'started_at_kst':datetime.fromisoformat(run['started_at']).astimezone(timezone(timedelta(hours=9))).isoformat(),
        'finished_at_kst':end.astimezone(timezone(timedelta(hours=9))).isoformat(),'elapsed_seconds':run['elapsed_seconds'],
        'attempts_per_minute':rate,'cost_usd':run['stats']['known_actual_usd'],'remaining_cost_cap_usd':25-run['stats']['cost_guard_usd'],
        'unknown_reserve_usd':run['stats']['unknown_or_inflight_reserved_usd'],'generation_attempts':50,'rate_limit_429':0,
        'no_generation_attempt_yet':9596,'same_rate_full_cost_projection':run['stats']['known_actual_usd']/50*9646,
        'counterfactual_finish_if_no_quality_stop_kst':(end+timedelta(minutes=9596/rate)).astimezone(timezone(timedelta(hours=9))).isoformat(),
        'actual_finish_estimate':None,'stop_reason':'content_quality_gate','new_human_reviews':0,'new_published':0}
    save(folder/'pilot-metrics.json',metrics)
    print(json.dumps(metrics,ensure_ascii=False))


if __name__=='__main__':main()
