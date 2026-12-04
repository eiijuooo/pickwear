import copy
import unittest
from unittest.mock import patch
from api_gateway.outfit_completion import choose
from api_gateway.outfit_style_selection import VERSION,prefer,prefer_swap
from api_gateway.outfit import build_outfit_sets,swap_outfit
from api_gateway.outfit_item_context import item_context
from api_gateway.outfit_service import selection_policy
from search_engine.config import DEFAULT_MODES
from tests.test_outfit import fixture,PARAM


class StyleSelectionTests(unittest.TestCase):
    def test_direct_evidence_only_with_bounded_loss_same_season_and_no_extra_conflict(self):
        items,rows=fixture();params={**PARAM,'_outfit_policy':VERSION,'style_ids':['casual'],
            'anchor_item_id':'pants00','season':'winter','_style_bonus':{'pants00':.02,'top01':.01}}
        for i in items.values():i['season']=['winter']
        def c(top,score,tier=3):return {'ids':(top,'pants00','outer00'),'season':tier,'parts':{'set_score':score,'set_total_price':120000}}
        base=c('top00',.8);direct=c('top01',.795)
        chosen,info=prefer([base,direct],base,items,params)
        self.assertEqual(chosen,direct);self.assertTrue(info['applied'])
        for bad in (c('top01',.78),c('top01',.795,2)):
            self.assertEqual(prefer([base,bad],base,items,params)[0],base)
        items['top01']['season']=['summer']
        self.assertEqual(prefer([base,direct],base,items,params)[0],base)
        self.assertFalse(prefer([base],base,items,params)[1]['applied'])

    def test_or_never_requires_balanced_labels_and_no_selection_preserves_order(self):
        items,_=fixture();p={**PARAM,'style_ids':['street','casual'],'_style_bonus':{'top01':.02}}
        a={'ids':('top00',),'season':0,'parts':{'set_score':.8,'set_total_price':100}}
        b={'ids':('top01',),'season':0,'parts':{'set_score':.799,'set_total_price':200}}
        self.assertEqual(prefer([a,b],a,items,p)[0],b)
        self.assertEqual(prefer([a,b],a,items,{**p,'style_ids':[]})[0],a)
        self.assertEqual(prefer([a,b],a,items,{**p,'_style_bonus':{}})[0],a)

    def test_swap_bound_preserves_price_fields_and_existing_item_score(self):
        items,_=fixture();p={**PARAM,'_outfit_policy':VERSION,'style_ids':['casual'],'_style_bonus':{'top01':.02},
            'item_ids':['top02','pants00','outer00'],'swap_slot':'top'}
        rows=[{'item_id':'top00','set_score':.8,'set_total_price':90000,'delta_price':1000},
              {'item_id':'top01','set_score':.795,'set_total_price':92000,'delta_price':3000}]
        original=copy.deepcopy(rows)
        ordered,_=prefer_swap(rows,items,p,lambda *a:0,DEFAULT_MODES)
        self.assertEqual([r['item_id'] for r in ordered],['top01','top00']);self.assertEqual(rows,original)

    def test_combinations_and_clock_exhaustion_never_return_partial_best(self):
        items,rows=fixture();p={**PARAM,'_outfit_policy':VERSION}
        with patch('api_gateway.outfit_style_selection.MAX_COMBINATIONS',1):
            result=build_outfit_sets(items,rows,p)
            self.assertEqual(result['sets'],[]);self.assertEqual(result['outfit_context']['status'],'selection_limit_reached')
        with patch('api_gateway.outfit_completion.perf_counter',side_effect=[0,3]):
            result=build_outfit_sets(items,rows,p)
            self.assertEqual(result['sets'],[]);self.assertEqual(result['outfit_context']['selection']['limit_reached'],'calculation_time')

    def test_policy_version_and_stable_first_for_one_or_five(self):
        items,rows=fixture();p={**PARAM,'_outfit_policy':VERSION,'anchor_item_id':'pants00','style_ids':['classic'],'_style_bonus':{'top01':.02}}
        one=build_outfit_sets(items,rows,{**p,'set_count':1});five=build_outfit_sets(items,rows,{**p,'set_count':5})
        self.assertEqual([r['item_id'] for r in one['sets'][0]],[r['item_id'] for r in five['sets'][0]])
        self.assertEqual(one['outfit_context']['policy_version'],VERSION)
        with patch.dict('os.environ',{'OUTFIT_SELECTION_POLICY':VERSION}):self.assertEqual(selection_policy(),VERSION)

    def test_registered_outer_and_anchor_conflicts_not_hidden_by_top_priority(self):
        item={'season':['spring','summer'],'thickness':'thin','sleeve':'none'}
        with patch('api_gateway.outfit_item_context.observation',return_value=None):
            result=item_context(item,'winter')['season_registration']
        self.assertEqual(result['status'],'not_listed');self.assertEqual(result['registered'],['spring','summer'])
        self.assertIn('not_warmth',result['scope'])

    def test_photo_detail_notice_is_not_a_garment_exclusion(self):
        with patch('api_gateway.outfit_item_context.observation',return_value={'whole_garment_visible':False,'visibility_reason':'zipper_detail_only','image_sha256':'bound'}):
            result=item_context({},None)['outfit_visual_context']
        self.assertFalse(result['outfit_excluded']);self.assertEqual(result['next_action'],'view_seller_or_replace_this_slot')


if __name__=='__main__':unittest.main()
