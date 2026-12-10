"""Contain repeated errors by registered garment cohort, never rewrite evidence."""
from collections import Counter,defaultdict

REPEAT=2
GLOBAL_COHORTS=3
GLOBAL_SCHEMA_ERRORS=2
CRITICAL_PREFIXES=('contradiction:','target_feature_contamination:','partial_view_outline',
    'visibility_unverified:','partial_plain_surface','present_evidence_','duplicate_pocket')
BOUNDARY_HOLDS=('small_mark_not_dominant_graphic','adjustment_string_not_decorative_bow',
    'pants_concealed_closure_requires_independent_evidence','ordinary_fly_not_concealed_design')


class Quality:
    def __init__(self):
        self.counts=defaultdict(Counter);self.isolated={};self.global_counts=Counter();self.reason=None

    @staticmethod
    def cohort(job):return job['category_l1']+'|'+str(job['target_hint'].get('category_l2'))

    def record(self,job,result):
        if not result:return
        cohort=self.cohort(job)
        if result.get('stage') in ('parse_failure','contract_failure'):
            self.global_counts['schema']+=1
            if self.global_counts['schema']>=GLOBAL_SCHEMA_ERRORS:self.reason='repeated_global_output_contract_failure'
        issues=result.get('issues',[])+result.get('content_holds',[])
        if any(str(issue) in ('provider_http_400','provider_http_401','provider_http_403') for issue in issues):
            self.reason='provider_request_or_authorization_rejected'
        for issue in set(issues):
            if issue=='identity_binding_mismatch':self.reason='identity_binding_mismatch'
            if issue.startswith(CRITICAL_PREFIXES) or issue in BOUNDARY_HOLDS:
                self.counts[cohort][issue]+=1
                if self.counts[cohort][issue]>=REPEAT:self.isolated[cohort]=issue
        affected=defaultdict(set)
        for group,counts in self.counts.items():
            for issue,n in counts.items():
                if n>=REPEAT:affected[issue.split(':')[0]].add(group)
        if any(len(groups)>=GLOBAL_COHORTS for groups in affected.values()):
            self.reason='same_contract_or_observation_error_across_cohorts'

    def state(self):return {'isolated_cohorts':self.isolated,'global_stop':self.reason,
        'counts':dict(self.counts),'human_review_count':0,'observations_modified':False}
