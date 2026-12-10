"""New prompt cannot weaken target/visibility/closure quarantine or invent labels."""
import copy
import unittest
from unittest.mock import patch
from tests.test_catalog_label_resume import observation
from tools.catalog_followup import observation_contract as candidate
from tools.catalog_final import resume_contract as old


class ReobservationContractTests(unittest.TestCase):
    def check(self, value, hint=None):
        hint = hint or {'category_l1':'pants','category_l2':'슬랙스'}
        original = copy.deepcopy(value)
        result = candidate.validate(value, {'id':'001'}, {'id':'001'}, hint)
        expected = old.validate(value, {'id':'001'}, {'id':'001'}, hint)
        self.assertEqual(value, original)
        for key in ('publication','issues','content_holds','classification','valid'):
            self.assertEqual(result.get(key), expected.get(key))
        return result

    def test_prompt_contains_target_scope_not_name_price_or_prior_result(self):
        hint = candidate.target_hint({'category_l1':'pants','category_l2':'스웨트/트레이닝',
            'name':'SECRET-NAME','brand':'BRAND','price':99999,'color':'gray'})
        text = candidate.prompt(hint)
        self.assertIn('소매·몸판을 가진', text)
        self.assertIn('일반 바지 플라이', text)
        for value in ('SECRET-NAME', 'BRAND', '99999'): self.assertNotIn(value, text)
        self.assertEqual(candidate.schema(), old.schema())

    def test_old_closure_quarantine_is_retained(self):
        value = observation(); value['target']['kind']='pants'
        value['features'].update(concealed_closure='present',plain_surface='present')
        result = self.check(value)
        self.assertEqual(result['publication'],'hold')
        self.assertIn('pants_concealed_closure_requires_specific_visual_evidence',result['content_holds'])

    def test_partial_or_other_target_cannot_be_newly_admitted(self):
        value = observation(); value['target'].update(kind='pants',view='partial')
        self.assertEqual(self.check(value)['publication'],'hold')
        value['target'].update(kind='shirt_blouse',view='whole')
        self.assertIn('catalog_target_mismatch',self.check(value)['content_holds'])

    def test_sweat_and_conflicts_still_held_without_editing_response(self):
        value = observation(); value['target']['kind']='pants'
        value['features']['sweat_structure']='present'
        self.assertEqual(self.check(value)['publication'],'hold')
        value['features'].update(sweat_structure='unobservable',cargo_pockets='present',utility_pockets='present')
        self.assertIn('duplicate_pocket_evidence',self.check(value)['issues'])

    def test_visibility_unknown_is_not_a_neutral_success(self):
        value = observation(); value['target'].update(status='ambiguous',kind='uncertain',view='detail',
            outline_visible=False,surface_visible=False,closure_visible=False)
        value['features']={k:'unobservable' for k in old.features()}
        result=self.check(value)
        self.assertEqual(result['publication'],'hold')
        self.assertNotEqual(result.get('classification',{}).get('state'),'neutral_basic')

    def test_runtime_new_contract_keeps_old_full_target_guards(self):
        from tests.test_style_observation_admission import TargetObservationAdmissionTests
        from common.style_observation_admission import feature_source, REOBSERVATION_CONTRACT, REOBSERVATION_VALIDATION
        raw,label,item=TargetObservationAdmissionTests().sample()
        raw['binding']['contract_version']=REOBSERVATION_CONTRACT
        with self.assertRaisesRegex(ValueError,'not_pinned'):feature_source(raw,label,item)
        label['validation_version']=REOBSERVATION_VALIDATION
        self.assertEqual(feature_source(raw,label,item),raw['value']['features'])
        raw['value']['features']['concealed_closure']='present'
        with self.assertRaisesRegex(ValueError,'pants_concealed_closure'):feature_source(raw,label,item)


if __name__ == '__main__': unittest.main()
