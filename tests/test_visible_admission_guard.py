import unittest
from common.style_visible_admission import reasons
from tools.catalog_followup.expanded_quality import Quality


class VisibleAdmissionTests(unittest.TestCase):
    def test_rear_collar_is_not_front_lapel(self):
        value={'target':{'description':'검정 코트 뒷면'},'features':{'lapel_tailoring':'present'},'evidence':[]}
        self.assertIn('rear_view_front_feature_requires_evidence:lapel_tailoring',reasons(value))

    def test_visible_front_lapel_not_blanket_banned(self):
        self.assertFalse(reasons({'target':{'description':'앞면의 재킷 라펠'},'features':{'lapel_tailoring':'present'}}))

    def test_photographic_texture_does_not_prove_fabric_composition(self):
        self.assertTrue(reasons({'target':{'description':'면 소재 후드'},'features':{}}))

    def test_cohort_isolation_keeps_other_cohorts_independent(self):
        q=Quality();job={'category_l1':'outer','target_hint':{'category_l2':'후드집업'}}
        result={'stage':'content_hold','issues':['contradiction:knit_structure:sweat_structure']}
        q.record(job,result);q.record(job,result)
        self.assertIn('outer|후드집업',q.isolated);self.assertIsNone(q.reason)
        self.assertNotIn('pants|데님',q.isolated)

    def test_global_schema_error_does_not_continue_batches(self):
        q=Quality();job={'category_l1':'top','target_hint':{'category_l2':'셔츠'}}
        for _ in range(2):q.record(job,{'stage':'contract_failure','issues':['attribute_evidence_contract']})
        self.assertEqual(q.reason,'repeated_global_output_contract_failure')


if __name__=='__main__':unittest.main()
