import copy
import unittest
from unittest.mock import patch
from api_gateway.outfit import build_outfit_sets,swap_outfit
from api_gateway.outfit_completion import role,POLICY_VERSION
from tests.test_outfit import fixture,PARAM


def build(items,rows,**changes):
    return build_outfit_sets(items,rows,{**PARAM,'_outfit_policy':POLICY_VERSION,**changes})


class CompletenessTests(unittest.TestCase):
    def setUp(self):
        self.observed=patch('api_gateway.outfit_completion.observation',side_effect=lambda i:
            {'separate_inner':'present','low_open_neck':'present'} if i.get('item_id')=='top00' else None)
        self.observed.start();self.addCleanup(self.observed.stop)

    def test_layer_detection_is_specific_not_all_sleeveless_or_cardigans(self):
        i={'item_id':'top00','category_l1':'top','category_l2':'민소매','sub_category_raw':'베스트','sleeve':'sleeveless','name':'램스울 니트 베스트'}
        self.assertTrue(role(i)['base_layer_required'])
        for changes in ({'name':'코튼 탱크 탑','sub_category_raw':'탱크탑'},
                        {'name':'버튼 카디건','sub_category_raw':'카디건','sleeve':'long'},
                        {'category_l1':'outer'},{'sleeve':'unknown'},{'item_id':'unobserved-knit-vest'}):
            self.assertFalse(role({**i,**changes})['base_layer_required'])

    def test_missing_inner_removed_from_generation_and_swaps_but_catalog_unchanged(self):
        items,rows=fixture();items['top00'].update(name='니트 베스트',category_l2='민소매',sub_category_raw='베스트',sleeve='sleeveless')
        original=copy.deepcopy(items);result=build(items,rows,anchor_item_id='pants00')
        self.assertNotIn('top00',[r['item_id'] for s in result['sets'] for r in s])
        self.assertTrue(all({r['slot'] for r in s}>={'top','bottom'} for s in result['sets']))
        params={**PARAM,'_outfit_policy':POLICY_VERSION,'item_ids':[r['item_id'] for r in result['sets'][0]],'swap_slot':'top','limit':50}
        # A stale/manual pool cannot bypass the replacement filter.
        result['_pools']['top'].append({'item_id':'top00','item_score':1,'raw':1,'role':'anchor'})
        swap=swap_outfit(items,result['_pools'],params)
        self.assertNotIn('top00',[r['item_id'] for r in swap['alternatives']])
        self.assertEqual(original,items)

    def test_fixed_layer_is_preserved_as_input_and_explains_no_hidden_owned_inner(self):
        items,rows=fixture();items['top00'].update(name='니트 베스트',sub_category_raw='베스트',sleeve='sleeveless')
        result=build(items,rows,anchor_item_id='top00')
        self.assertEqual(result['sets'],[])
        self.assertEqual(result['outfit_context']['status'],'fixed_top_needs_unprovided_inner')
        self.assertFalse(result['outfit_context']['external_owned_clothes_assumed'])

    def test_best_first_is_not_the_greedy_first_and_does_not_depend_on_requested_count(self):
        items,rows=fixture();matrix={'top00':{'outer00':0,'pants00':.5},'outer00':{'pants00':.5},
                                  'top01':{'outer01':1,'pants00':.5},'outer01':{'pants00':.5}}
        params={**PARAM,'anchor_item_id':'pants00','set_count':1}
        old=build_outfit_sets(items,rows,params,similarities=matrix)
        new=build_outfit_sets(items,rows,{**params,'_outfit_policy':POLICY_VERSION},similarities=matrix)
        several=build_outfit_sets(items,rows,{**params,'set_count':3,'_outfit_policy':POLICY_VERSION},similarities=matrix)
        self.assertGreater(new['sets'][0][0]['set_score'],old['sets'][0][0]['set_score'])
        self.assertEqual([r['item_id'] for r in new['sets'][0]],[r['item_id'] for r in several['sets'][0]])
        decision=several['outfit_context']['selection']['choices'][0]
        self.assertEqual(decision['selection_diversity_penalty'],0)
        self.assertEqual(decision['ids'],several['outfit_context']['selection']['best_before_diversity']['ids'])

    def test_does_not_fill_three_by_reusing_items_or_missing_base_slots(self):
        items,rows=fixture();items={k:v for k,v in items.items() if k not in ('top02','top03','top04','top05','top06','top07')}
        result=build(items,[r for r in rows if r['item_id'] in items],anchor_item_id='pants00')
        self.assertEqual(len(result['sets']),2)
        nonfixed=[r['item_id'] for s in result['sets'] for r in s if not r['locked']]
        self.assertEqual(len(nonfixed),len(set(nonfixed)))
        for s in result['sets']:
            self.assertEqual(sum(r['price'] for r in s),s[0]['set_total_price'])
            self.assertEqual([r['item_id'] for r in s if r['locked']],['pants00'])

    def test_explicit_outer_not_silently_omitted(self):
        items,rows=fixture();items={k:v for k,v in items.items() if v['category_l1']!='outer'};rows=[r for r in rows if r['item_id'] in items]
        self.assertEqual(build(items,rows,include_outer='yes')['sets'],[])
        auto=build(items,rows,include_outer='auto')
        self.assertTrue(auto['sets']);self.assertTrue(auto['outfit_context']['selection']['outer_omitted'])


if __name__=='__main__':unittest.main()
