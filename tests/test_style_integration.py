import copy
import unittest
from unittest.mock import patch
from common.style_policy import calculate, policy, audience_matches, validate_selection
from tools.style_integration.observation import validate, features


class StyleContractTests(unittest.TestCase):
    def observations(self, **present):
        return {k:present.get(k,'unobservable') for k in features()}

    def test_neutral_is_valid_not_hallucination(self):
        value=self.observations(plain_surface='present',regular_outline='present')
        v=validate(value,{'item_id':'a'},{'item_id':'a'})
        self.assertTrue(v['valid']);self.assertEqual(v['classification']['state'],'neutral_basic')
        self.assertLess(v['classification']['styles']['minimal']['degree'],2)

    def test_unknown_valid_but_not_published(self):
        v=validate(self.observations(),{},{});self.assertTrue(v['valid'])
        self.assertEqual(v['classification']['state'],'undeterminable');self.assertEqual(v['publication'],'hold')

    def test_missing_not_zero_filled(self):
        self.assertFalse(validate({}, {}, {})['valid'])

    def test_extra_source_is_blocked(self):
        value=self.observations();value['catalog_field']='name'
        self.assertFalse(validate(value,{}, {})['valid'])

    def test_cross_side_identity(self):
        self.assertFalse(validate(self.observations(),{'item_id':'before'},{'item_id':'after'})['valid'])

    def test_contradiction_blocked(self):
        v=validate(self.observations(plain_surface='present',large_graphic='present'),{}, {})
        self.assertFalse(v['valid'])

    def test_duplicate_pocket_blocked(self):
        self.assertFalse(validate(self.observations(utility_pockets='present',cargo_pockets='present'),{}, {})['valid'])

    def test_mixed_counter_not_blanket_degree_one(self):
        value=self.observations(large_graphic='present',oversized_outline='present',rib_trim='present',lapel_tailoring='present')
        self.assertEqual(calculate(value)['styles']['street']['degree'],2)

    def test_no_cross_style_normalization(self):
        value=self.observations(utility_pockets='present',straight_work_cut='present')
        p=policy();a=calculate(value,p)['styles']['workwear']
        p['styles']=[s for s in p['styles'] if s['key']=='workwear']
        self.assertEqual(a,calculate(value,p)['styles']['workwear'])

    def test_audience_meanings(self):
        self.assertTrue(audience_matches({'gender':'unisex'},'men'))
        self.assertTrue(audience_matches({'gender':'unisex'},'women'))
        self.assertFalse(audience_matches({'gender':'men'},'unisex'))
        self.assertFalse(audience_matches({'gender':'women'},'unisex'))

    def test_selection_max_two_and_unique(self):
        self.assertEqual(validate_selection([]),[])
        for ids in [['casual']*2,['casual','street','classic'],['unknown']]:
            with self.assertRaises(ValueError):validate_selection(ids)

    def test_schema_has_no_style_references_or_arithmetic(self):
        from tools.style_integration.observation import schema
        self.assertEqual(set(schema()['properties']),set(features()))
        self.assertTrue(all(v['enum']==['present','absent','unobservable'] for v in schema()['properties'].values()))

if __name__=='__main__':unittest.main()
