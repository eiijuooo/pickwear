import copy
from datetime import date
import unittest
from common.schema import ParsedQuery
from common.outfit_schema import OutfitRequest,OutfitSwapRequest
from pydantic import ValidationError
from common.colors import harmonizes,item_harmony
from api_gateway.outfit import build_outfit_sets,swap_outfit,OutfitError,template_for
from api_gateway.outfit_pool import eligible,make_pools,score_pools,select_candidates
from api_gateway.outfit_scores import item_score,set_components,anchor_fit
from search_engine.config import DEFAULT_MODES

P=ParsedQuery(raw='').model_dump()
M=DEFAULT_MODES
PARAM={'budget':200000,'user_id':'test','set_count':3,'target_audience':'all','include_outer':'yes','season':None}

def fixture():
    items={}
    for category in ('top','pants','outer'):
        for i in range(8):
            key=f'{category}{i:02}'
            items[key]={'item_id':key,'name':key,'category_l1':category,'category_l2':category+str(i%2),
                'price':30000+i*1000,'color':'black','gender':'unisex','season':['spring','fall'],
                'curation_status':'approved','curation_reasons':[],'registered_at':date(2026,1,i+1)}
    return items,[{'item_id':k,'score':1-i/100} for i,k in enumerate(items)]

def build(items=None,candidates=None,**params):
    data,rows=fixture()
    return build_outfit_sets(items if items is not None else data,candidates if candidates is not None else rows,{**PARAM,**params})

class OutfitTests(unittest.TestCase):
    def test_public_mean_component_uses_existing_item_scores(self):
        items,_=fixture()
        parts=set_components([{'item_id':'top00','item_score':.2},{'item_id':'pants00','item_score':.6}],items,200000,P,M,{})
        self.assertAlmostEqual(parts['item_mean_score'],.4)
        self.assertAlmostEqual(parts['set_score'],.45*.4+.25*(.4*.7)+.20*.65+.10*(60000/200000/.85))
    def test_three_sets_under_budget_and_string_ids(self):
        result=build();self.assertEqual(len(result['sets']),3)
        for outfit in result['sets']:
            self.assertLessEqual(sum(r['price'] for r in outfit),PARAM['budget'])
            self.assertTrue(all(isinstance(r['item_id'],str) for r in outfit))
    def test_no_reuse_between_sets(self):
        ids=[r['item_id'] for outfit in build()['sets'] for r in outfit];self.assertEqual(len(ids),len(set(ids)))
    def test_pure_no_mutation(self):
        items,rows=fixture();original=copy.deepcopy((items,rows));build(items,rows)
        self.assertEqual((items,rows),original)
    def test_bundle_and_category_conflict_and_rejected_excluded(self):
        items,rows=fixture();items['top00']['curation_reasons']=['bundle'];items['pants00']['curation_reasons']=['category_mismatch'];items['outer00']['curation_status']='rejected'
        used={r['item_id'] for outfit in build(items,rows)['sets'] for r in outfit}
        self.assertFalse(used&{'top00','pants00','outer00'})
    def test_gender_filter_includes_unisex(self):
        items,_=fixture();i=items['top00']
        self.assertTrue(eligible(i,{**PARAM,'target_audience':'women'},M));i['gender']='men'
        self.assertFalse(eligible(i,{**PARAM,'target_audience':'women'},M))
    def test_gender_off_does_not_filter_or_bonus(self):
        items,_=fixture();i=items['top00'];i['gender']='men';m={**M,'GENDER':'off'}
        self.assertTrue(eligible(i,{**PARAM,'target_audience':'women'},m))
        self.assertEqual(item_score(i,0,0,'none',P,{**PARAM,'target_audience':'men'},m),.12)
    def test_season_filter(self):
        items,_=fixture();self.assertFalse(eligible(items['top00'],{**PARAM,'season':'summer'},{**M,'SEASON':'filter'}))
    def test_season_soft_bonus(self):
        items,_=fixture();i=items['top00'];self.assertEqual(item_score(i,0,0,'none',P,{**PARAM,'season':'spring'},M),.17)
    def test_template_auto_summer(self):
        self.assertEqual(template_for({'season':'summer'}),'no_outer');self.assertEqual(template_for({}),'with_outer')
    def test_anchor_outer_forces_template(self):
        items,_=fixture();self.assertEqual(template_for({'include_outer':'no'},items['outer00']),'with_outer')
    def test_anchor_in_every_set(self):
        for outfit in build(anchor_item_id='top00')['sets']:
            self.assertEqual([r['item_id'] for r in outfit if r['locked']],['top00'])
    def test_anchor_price_budget_shortfall(self):
        result=build(anchor_item_id='top00',budget=20000)
        self.assertEqual(result['sets'],[]);self.assertEqual(result['budget_shortfall'],{'anchor_price':30000,'min_required':90000})
    def test_anchor_remaining_minimum_shortfall(self):
        self.assertEqual(build(anchor_item_id='top00',budget=80000)['budget_shortfall']['min_required'],90000)
    def test_anchor_invalid_or_bundle(self):
        with self.assertRaises(OutfitError):build(anchor_item_id='missing')
        items,rows=fixture();items['top00']['curation_reasons']=['bundle']
        with self.assertRaises(OutfitError):build(items,rows,anchor_item_id='top00')
    def test_reserves_cheapest_remaining_slots(self):
        items,rows=fixture()
        for key,i in items.items():i['price']=40000 if key.startswith(('top','pants')) else 50000
        items['top00']['price']=90000
        result=build(items,rows,budget=140000,set_count=1)
        self.assertEqual(len(result['sets'][0]),3);self.assertNotIn('top00',[r['item_id'] for r in result['sets'][0]])
    def test_missing_outer_returns_two_items(self):
        items,rows=fixture();items={k:v for k,v in items.items() if not k.startswith('outer')};rows=[r for r in rows if r['item_id'] in items]
        self.assertTrue(all(len(s)==2 for s in build(items,rows)['sets']))
    def test_insufficient_candidates(self):
        with self.assertRaises(OutfitError):build(candidates=[])
    def test_set_diversification_penalty_changes_next_choice(self):
        result=build(set_count=2);self.assertNotEqual(result['sets'][0][0]['category_l2'],result['sets'][1][0]['category_l2'])
    def test_same_season_required_with_filter(self):
        items,rows=fixture()
        for k in items:
            if k.startswith('pants'):items[k]['season']=['summer']
        result=build_outfit_sets(items,rows,PARAM,modes={**M,'SEASON':'filter'})
        self.assertTrue(all(all(set(s[0]['season'])&set(r['season']) for r in s) for s in result['sets']))
    def test_pool_supplement_fifteen_and_fallback_raw(self):
        items,rows=fixture();pools=make_pools([{'item_id':'top00','raw':1,'role':'anchor'}],items,PARAM,P,M)
        self.assertEqual(len(pools['pants'] if 'pants' in pools else pools['bottom']),8)
        self.assertTrue(all(r['raw']==.12 for r in pools['bottom']))
    def test_item_score_formula(self):
        items,_=fixture();self.assertEqual(item_score(items['top00'],1,2,'anchor',P,PARAM,M),.645)
    def test_color_mismatch_no_query_bonus(self):
        items,_=fixture();i=items['top00'];q={**P,'colors':['black']}
        i['curation_reasons']=['color_mismatch'];self.assertEqual(item_score(i,0,0,'none',q,PARAM,M),.12)
    def test_harmony_groups_and_symmetry(self):
        for a,b in [('black','red'),('brown','green'),('wine','purple'),('mint','skyblue')]:self.assertTrue(harmonizes(a,b) and harmonizes(b,a))
        self.assertFalse(harmonizes('red','green'))
    def test_harmony_off(self):
        self.assertTrue(item_harmony({'color':'red'},{'color':'green'},{**M,'COLOR_MAIN':'off'}))
    def test_anchor_fit_missing_vectors(self):
        items,_=fixture();self.assertAlmostEqual(anchor_fit(items['top00'],items['pants00'],{},M),.85)
    def test_set_formula_fallback_and_budget_peak(self):
        items,_=fixture();rows=[{'item_id':'top00','item_score':.5},{'item_id':'pants00','item_score':.5}]
        parts=set_components(rows,items,60000/.85,P,M,{})
        self.assertAlmostEqual(parts['compatibility_score'],.35);self.assertAlmostEqual(parts['set_score'],.45*.5+.25*.35+.2*.65+.1)
    def test_compatibility_clips_and_color_blend(self):
        items,_=fixture();rows=[{'item_id':'top00','item_score':.5},{'item_id':'pants00','item_score':.5}]
        self.assertEqual(set_components(rows,items,100000,P,M,{'top00':{'pants00':2}})['compatibility_score'],1)
        self.assertEqual(set_components(rows,items,100000,P,M,{'top00':{'pants00':0}},1)['compatibility_score'],1)
    def test_query_match_default(self):
        self.assertEqual(build()['sets'][0][0]['query_match_score'],.65)
    def test_swap_excludes_seen_and_current(self):
        items,rows=fixture();built=build(items,rows);current=built['sets'][0];ids=[r['item_id'] for r in current]
        params={**PARAM,'item_ids':ids,'swap_slot':'bottom','exclude_item_ids':['pants01'],'limit':6}
        result=swap_outfit(items,built['_pools'],params)
        self.assertTrue(result['alternatives']);self.assertTrue(all(r['item_id'] not in set(ids+['pants01']) and r['set_total_price']<=PARAM['budget'] for r in result['alternatives']))
    def test_swap_budget_and_exhausted_reasons(self):
        items,rows=fixture();built=build(items,rows);ids=[r['item_id'] for r in built['sets'][0]]
        p={**PARAM,'item_ids':ids,'swap_slot':'bottom','budget':1}
        self.assertEqual(swap_outfit(items,built['_pools'],p)['empty_reason'],'budget')
        p.update(budget=200000,exclude_item_ids=list(items))
        self.assertEqual(swap_outfit(items,built['_pools'],p)['empty_reason'],'no_candidates')
    def test_invalid_slot_duplicates_and_unknown_id(self):
        items,_=fixture()
        with self.assertRaises(OutfitError):swap_outfit(items,{},dict(PARAM,item_ids=['top00','top01'],swap_slot='top'))
        with self.assertRaises(OutfitError):swap_outfit(items,{},dict(PARAM,item_ids=['missing','pants00'],swap_slot='top'))
    def test_schema_rejects_boolean_budget_and_bad_target(self):
        with self.assertRaises(ValidationError):OutfitRequest(user_id='u',budget=True)
        with self.assertRaises(ValidationError):OutfitRequest(user_id='u',budget=100,target_audience='unsupported')
        self.assertEqual(OutfitRequest(user_id='u',budget=100,target_audience='unisex').target_audience,'unisex')
