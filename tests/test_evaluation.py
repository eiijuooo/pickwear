"""Independent hand-calculated expectations, no API-derived expected ranks."""
import unittest
from evaluation.metrics import (coverage, diversity, persona_response, outfit_validity,
                                matches, search_metrics, latency, ai_delta)


def item(key, category='a', price=10, slot='top'):
    return dict(item_id=key, category_l2=category, price=price, slot=slot, curation_reasons=[])


class EvaluationTests(unittest.TestCase):
    def test_coverage_union_not_total_impressions(self):
        result=coverage([[item('a'),item('b')],[item('b'),item('c')]],10)
        self.assertEqual(result['value'],.3); self.assertEqual(result['unique_items'],3)
    def test_coverage_top50_boundary(self):
        self.assertEqual(coverage([[item(str(i)) for i in range(51)]],100)['value'],.5)
    def test_zero_catalog_unknown(self):
        self.assertIsNone(coverage([],0)['value'])
    def test_diversity_average(self):
        self.assertEqual(diversity([[item('a','x'),item('b','y')],[item('c','x')]])['value'],1.5)
    def test_diversity_empty(self):
        self.assertIsNone(diversity([])['value'])
    def test_jaccard_pairs(self):
        result=persona_response({'p':[item('a'),item('b')],'q':[item('b'),item('c')],'r':[item('d')]})
        self.assertEqual(len(result['pairs']),3)
        self.assertAlmostEqual(result['value'],8/9)
    def test_jaccard_empty_unknown(self):
        self.assertIsNone(persona_response({'p':[],'q':[]})['value'])
    def test_search_all_conditions(self):
        row={'color':'black','category_l2':'슬랙스','price':20000}
        self.assertTrue(matches(row,{'color_main':'black','category_l2':'슬랙스','price_max':20000}))
        self.assertFalse(matches(row,{'color_main':'black','category_l2':'데님'}))
    def test_search_missing_condition_false(self):
        self.assertFalse(matches({}, {'color_main':'black'}))
    def test_empty_expectation_invalid(self):
        with self.assertRaises(ValueError):matches({}, {})
    def test_mrr_and_hit(self):
        cases=[{'expect':{'color_main':'black'},'results':[{'color':'white'},{'color':'black'}]},
               {'expect':{'color_main':'black'},'results':[]}]
        result=search_metrics(cases)
        self.assertEqual(result['mrr']['value'],.25)
        self.assertEqual(result['hit_rate_at_10']['value'],.5)
    def test_hit10_boundary(self):
        case={'expect':{'color_main':'black'},'results':[{'color':'white'}]*10+[{'color':'black'}]}
        result=search_metrics([case]);self.assertEqual(result['hit_rate_at_10']['value'],0)
        self.assertEqual(result['mrr']['value'],1/11)
    def test_latency_linear_percentile(self):
        result=latency([{'ms':x} for x in (0,100,200,300,400)],400)
        self.assertEqual(result['p50_ms'],200);self.assertEqual(result['p95_ms'],380)
        self.assertEqual(result['max_ms'],400)
    def test_ai_counter_difference(self):
        self.assertEqual(ai_delta({'A3':5},{'A3':7},4)['value'],.5)
    def test_ai_unavailable_not_zero(self):
        self.assertIsNone(ai_delta(None,{'A3':0},4)['value'])
    def test_counter_regression_unknown(self):
        self.assertEqual(ai_delta({'A3':5},{'A3':1},4)['status'],'unconfirmed')
    def test_outfit_general_and_fixed_separate(self):
        rows=[item('a',slot='top'),item('b',slot='bottom')]
        cases=[{'input':{'budget':20,'set_count':3},'body':{'sets':[rows]},'status':200},
               {'input':{'budget':20,'anchor_item_id':'c'},'body':{'sets':[rows]},'status':200}]
        self.assertEqual(outfit_validity(cases)['value'],1)
        self.assertEqual(outfit_validity(cases,True)['value'],0)
        self.assertEqual(outfit_validity(cases)['requested_sets'],3)
    def test_empty_sets_not_perfect(self):
        cases=[{'input':{'budget':1},'body':{'sets':[]},'status':400}]
        result=outfit_validity(cases)
        self.assertIsNone(result['value']);self.assertEqual(result['empty_results'],1)
    def test_duplicate_slots_invalid(self):
        cases=[{'input':{'budget':100},'body':{'sets':[[item('a'),item('b')]]},'status':200}]
        self.assertEqual(outfit_validity(cases)['value'],0)
    def test_budget_over_invalid(self):
        cases=[{'input':{'budget':19},'body':{'sets':[[item('a'),item('b',slot='bottom')]]},'status':200}]
        self.assertEqual(outfit_validity(cases)['value'],0)
    def test_bundle_exclusion_visible(self):
        row=item('b',slot='bottom');row['curation_reasons']=['bundle']
        cases=[{'input':{'budget':20},'body':{'sets':[[item('a'),row]]},'status':200}]
        self.assertFalse(outfit_validity(cases)['details'][0]['exclusions'])


if __name__=='__main__':unittest.main()
