import copy
import unittest
from common.style_visible_scope import features,validate


class VisibleScopeTests(unittest.TestCase):
    def value(self,view='partial',present=('denim_structure','cargo_pockets')):
        return {'target':{'status':'identified','kind':'pants','view':view,
            'outline_visible':view=='whole','surface_visible':True,'closure_visible':False,
            'description':'하반신 바지의 옆면 포켓과 표면이 보임'},
            'features':{k:'present' if k in present else 'unobservable' for k in features()},
            'evidence':[{'feature':k,'detail':'대상 바지에서 직접 보이는 '+k} for k in present]}

    def check(self,value):return validate(value,{'key':'same'},{'key':'same'},{'category_l1':'pants','category_l2':'데님'})

    def test_partial_evidence_can_support_style_without_outline(self):
        value=self.value();before=copy.deepcopy(value);result=self.check(value)
        self.assertEqual(result['publication'],'auto_candidate_pending_policy')
        self.assertEqual(result['scope'],'visible_features_only');self.assertEqual(before,value)

    def test_partial_not_inferred_neutral_or_outside(self):
        self.assertEqual(self.check(self.value(present=()))['publication'],'hold')
        self.assertEqual(self.check(self.value(present=('plain_surface',)))['publication'],'hold')

    def test_hidden_outline_and_closure_are_not_absence(self):
        for feature in ('regular_outline','concealed_closure'):
            value=self.value();value['features'][feature]='absent'
            self.assertEqual(self.check(value)['publication'],'hold')

    def test_upper_on_pants_and_contradiction_remain_blocked(self):
        for present in (('sweat_structure','rib_edges'),('knit_structure','sweat_structure')):
            self.assertEqual(self.check(self.value(present=present))['publication'],'hold')

    def test_small_logo_and_waist_tie_cannot_claim_large_graphic_or_bow(self):
        for key,text in (('large_graphic','작은 로고'),('bow_detail','허리끈 조절 매듭')):
            value=self.value(present=(key,));value['evidence'][0]['detail']=text
            self.assertEqual(self.check(value)['publication'],'hold')

    def test_ordinary_fly_not_repaired(self):
        value=self.value(present=('concealed_closure','pressed_line'));value['target']['closure_visible']=True
        result=self.check(value);self.assertEqual(result['publication'],'hold')
        self.assertEqual(value['features']['concealed_closure'],'present')

    def test_identity_and_evidence_links(self):
        value=self.value();value['evidence'].pop()
        self.assertEqual(self.check(value)['publication'],'hold')
        self.assertEqual(validate(self.value(),{}, {'different':1},{'category_l1':'pants'})['publication'],'hold')


if __name__=='__main__':unittest.main()
