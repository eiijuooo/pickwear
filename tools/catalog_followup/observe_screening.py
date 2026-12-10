"""Input-only containment for the existing paid queue; no label repair or retry."""
from collections import Counter
from .audit import OUT, read, sha
from tools.catalog_final.checkpoint import StopRun
from tools.catalog_final.resume_control import QualityControl

RUN = OUT/'supplemental-observation'
SWEAT_QUESTION = '하의 자체에서 보이는 특징만 기록. 상의용 sweat_structure를 판매명에서 추정하지 않음.'
REPEATED_LIMIT = 2


def selected_jobs(plan, jobs):
    gate=read(RUN/'input-gate.json'); review=read(RUN/'pilot-review.json')
    if (review.get('continue') is not True or review.get('input_gate_sha256')!=sha(RUN/'input-gate.json')
            or gate.get('queue_sha256')!=plan['queue_sha256'] or gate.get('human_review_count')!=0):
        raise StopRun('input_screening_missing_or_changed')
    selected=set(gate['allowed_item_ids']); remaining={r['item_id']:r for r in jobs[50:]}
    if (not selected or not selected.issubset(remaining)
            or any(remaining[k]['question']!=SWEAT_QUESTION for k in selected)):
        raise StopRun('screening_expands_or_retries_queue')
    for row in gate['rows']:
        job=remaining.get(row['item_id'])
        if job is None or row['image_sha256']!=job['image']['sha256']:
            raise StopRun('screening_image_binding_mismatch')
    return [r for r in jobs if r['item_id'] in selected]


class ScreenedQualityControl(QualityControl):
    """Keep every old gate and stop newly repeated contradictions as well."""
    def record(self,result):
        super().record(result)
        if not result or not self.window:return
        for issue in result.get('issues',[]):
            prefix=issue.split(':',1)[0]
            if prefix in ('contradiction','duplicate_pocket_evidence','visibility_absence_unverified'):
                self.window[-1].add(prefix)
        for reason in result.get('content_holds',[]):
            if reason in ('sweat_pants_feature_scope_unresolved',
                          'pants_concealed_closure_requires_specific_visual_evidence'):
                self.window[-1].add(reason)
        repeated=sorted(k for k,n in Counter(k for row in self.window for k in row).items() if n>=REPEATED_LIMIT)
        if repeated and self.reason is None:self.reason='repeated_common_error:'+','.join(repeated)
