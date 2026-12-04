import copy
import unittest
from unittest.mock import patch
from pydantic import ValidationError
from common.outfit_schema import OutfitRequest,OutfitSwapRequest
from api_gateway.outfit import build_outfit_sets,swap_outfit
from api_gateway.outfit_pool import eligible,supplement_season,score_pools
from api_gateway.outfit_top_requirement import REQUIREMENT,MAX_SUPPLEMENTS
from api_gateway.outfit_style_selection import prefer_swap,VERSION,REVISION
from search_engine.config import DEFAULT_MODES
from tests.test_outfit import fixture,PARAM,P


class ExplicitTopTests(unittest.TestCase):
    def fixture(self):
        items,rows=fixture()
        for k,i in items.items():
            if i['category_l1']=='top':i.update(sleeve='long',thickness='normal',season=['winter'])
        for n in range(20):
            k='thin'+str(n);items[k]={**items['top00'],'item_id':k,'price':10000+n,'sleeve':'long','thickness':'thin'}
        return items,rows

    def test_contract_is_optional_and_rejects_unsupported_condition(self):
        self.assertIsNone(OutfitRequest(user_id='u',budget=1000).top_requirement)
        for value in ('thin','warm',{'sleeve':'long'}):
            with self.assertRaises(ValidationError):OutfitRequest(user_id='u',budget=1000,top_requirement=value)
        self.assertEqual(OutfitSwapRequest(user_id='u',budget=1000,item_ids=['a','b'],swap_slot='top',top_requirement=REQUIREMENT).top_requirement,REQUIREMENT)

    def test_explicit_filter_supplements_even_when_winter_top_pool_is_already_full(self):
        items,rows=self.fixture();p={**PARAM,'_outfit_policy':'complete-first-v1','season':'winter','anchor_item_id':'pants00'}
        old=build_outfit_sets(items,rows,p)
        new=build_outfit_sets(items,rows,{**p,'top_requirement':REQUIREMENT})
        self.assertTrue(old['sets']);self.assertTrue(new['sets'])
        self.assertEqual(new['top_requirement_context']['supplemented_count'],MAX_SUPPLEMENTS)
        for s in new['sets']:
            top=next(i for i in s if i['slot']=='top');self.assertEqual((top['sleeve'],top['thickness']),('long','thin'))
            self.assertEqual([i['item_id'] for i in s if i['locked']],['pants00'])
            self.assertEqual(sum(i['price'] for i in s),s[0]['set_total_price'])
        self.assertEqual(build_outfit_sets(items,rows,{**p,'top_requirement':REQUIREMENT,'_top_supplement':False})['sets'],[])
        self.assertEqual([[i['item_id'] for i in s] for s in old['sets']],[[i['item_id'] for i in s] for s in build_outfit_sets(items,rows,p)['sets']])

    def test_missing_attributes_and_pack_gender_layer_budget_are_not_relaxed(self):
        items,_=self.fixture();p={**PARAM,'_outfit_policy':'complete-first-v1','preference_mode':'style_v2',
            'target_audience':'women','season':'winter','top_requirement':REQUIREMENT,'_top_cap':10020,'_season_exclude':['thin0']}
        items['thin1']['gender']='men';items['thin2']['is_bundle']=True;items['thin3']['sleeve']=None
        items['thin4']['thickness']='normal';items['thin5']['outfit_eligibility']={'eligible':False}
        pools={'top':[],'bottom':[],'outer':[]};supplement_season(pools,items,p,DEFAULT_MODES)
        ids={r['item_id'] for r in pools['top']};self.assertFalse(ids&{'thin0','thin1','thin2','thin3','thin4','thin5'})
        self.assertTrue(all(items[k]['price']<=10020 for k in ids))

    def test_replace_normal_top_without_rejecting_existing_set_and_keep_other_slots(self):
        items,rows=self.fixture();p={**PARAM,'_outfit_policy':'complete-first-v1','season':'winter','anchor_item_id':'pants00'}
        b=build_outfit_sets(items,rows,p);current=b['sets'][0];kept=[i for i in current if i['slot']!='top']
        sp={**p,'top_requirement':REQUIREMENT,'item_ids':[i['item_id'] for i in current],'swap_slot':'top','exclude_item_ids':[],
            '_top_cap':p['budget']-sum(i['price'] for i in kept)}
        pools=copy.deepcopy(b['_pools']);supplement_season(pools,items,sp,DEFAULT_MODES)
        score_pools(pools,items,sp,P,DEFAULT_MODES,items['pants00'])
        first=swap_outfit(items,pools,sp);self.assertTrue(first['alternatives'])
        a=first['alternatives'][0];self.assertEqual(a['set_total_price'],sum(i['price'] for i in kept)+a['price'])
        sp['item_ids']=[a['item_id'] if i['slot']=='top' else i['item_id'] for i in current]
        sp['exclude_item_ids']=[i['item_id'] for i in first['alternatives']]
        second=swap_outfit(items,pools,sp);self.assertTrue(second['alternatives'])
        self.assertTrue(all(i['item_id'] not in sp['exclude_item_ids']+sp['item_ids'] for i in second['alternatives']))
        before_apply={**sp,'item_ids':[i['item_id'] for i in current],'swap_slot':'outer'}
        blocked=swap_outfit(items,pools,before_apply)
        self.assertEqual(blocked['empty_reason'],'top_requirement_not_applied')
        self.assertEqual(blocked['alternatives'],[])

    def test_no_match_budget_and_fixed_top_conflict_are_explicit(self):
        items,rows=self.fixture();p={**PARAM,'_outfit_policy':'complete-first-v1','top_requirement':REQUIREMENT,'anchor_item_id':'pants00'}
        short=build_outfit_sets(items,rows,{**p,'budget':31000});self.assertTrue(short['budget_shortfall']);self.assertFalse(short['sets'])
        no=build_outfit_sets({k:i for k,i in items.items() if not k.startswith('thin')},rows,p)
        self.assertFalse(no['sets']);self.assertEqual(no['top_requirement_context']['status'],'no_registered_match')
        fixed=build_outfit_sets(items,rows,{**p,'anchor_item_id':'top00'})
        self.assertFalse(fixed['sets']);self.assertEqual(fixed['top_requirement_context']['status'],'fixed_top_conflict')

    def test_bounded_explicit_v1_does_not_return_partial_best(self):
        items,rows=self.fixture();p={**PARAM,'_outfit_policy':'complete-first-v1','top_requirement':REQUIREMENT}
        with patch('api_gateway.outfit_style_selection.MAX_COMBINATIONS',1):
            result=build_outfit_sets(items,rows,p)
        self.assertEqual(result['sets'],[]);self.assertEqual(result['outfit_context']['status'],'selection_limit_reached')

    def test_new_auto_outer_can_omit_outer_but_swap_never_uses_its_budget(self):
        items,rows=self.fixture();items['pants00']['price']=30000
        for i in items.values():
            if i['category_l1']=='outer':i['price']=50000
        p={**PARAM,'budget':40000,'_outfit_policy':'complete-first-v1','season':'winter',
            'top_requirement':REQUIREMENT,'anchor_item_id':'pants00','include_outer':'auto'}
        result=build_outfit_sets(items,rows,p)
        self.assertTrue(result['sets']);self.assertTrue(result['outfit_context']['selection']['outer_omitted'])
        self.assertEqual({i['slot'] for i in result['sets'][0]},{'top','bottom'})
        pools={'top':[],'bottom':[],'outer':[]}
        supplement_season(pools,items,{**p,'_top_cap':9000},DEFAULT_MODES)
        self.assertEqual(pools['top'],[])

    def test_v2_swap_compares_whole_set_without_counting_retained_style_as_new(self):
        items,_=self.fixture();p={**PARAM,'_outfit_policy':VERSION,'style_ids':['casual'],
            '_style_bonus':{'outer00':.02,'thin1':.02},'swap_slot':'top','item_ids':['top00','pants00','outer00']}
        rows=[{'item_id':'thin0','set_score':.8,'set_total_price':100000},
              {'item_id':'thin1','set_score':.795,'set_total_price':110000}]
        ordered,info=prefer_swap(rows,items,p,None,DEFAULT_MODES)
        self.assertEqual(ordered[0]['item_id'],'thin1');self.assertEqual(info['revision'],REVISION)
        self.assertEqual(info['base_ids'],['pants00','outer00','thin0'])
        self.assertEqual(info['direct_ids'],['thin1']);self.assertEqual(info['comparison_scope'],'whole_set')
        rows[1]['set_score']=.78
        self.assertEqual(prefer_swap(rows,items,p,None,DEFAULT_MODES)[0][0]['item_id'],'thin0')


if __name__=='__main__':unittest.main()
