import copy
import unittest
from api_gateway.outfit_swap_style import order, candidate_kind, VERSION


class SwapOrder(unittest.TestCase):
    def setUp(self):
        self.items={key:{'category_l1':'top','season':season} for key,season in
                    (('base',['fall']),('direct',['fall']),('neutral',['fall']),('summer',['summer']))}
        self.rows=[{'item_id':key,'set_score':score,'price':price} for key,score,price in
                   (('base',.81,25000),('neutral',.80,24000),('direct',.76,35000),('summer',.75,23000))]
        self.params={'preference_mode':'style_v2','style_ids':['classic','street'],'season':'fall',
                     '_outfit_policy':'complete-first-v1','_style_bonus':{'direct':.02,'summer':.02}}

    def test_existing_season_grade_then_direct_then_existing_score(self):
        priority=lambda item,p,m: 3 if 'fall' in item['season'] else 1
        original=copy.deepcopy(self.rows)
        rows, info=order(self.rows,self.items,self.params,priority,{})
        self.assertEqual([r['item_id'] for r in rows],['direct','base','neutral','summer'])
        self.assertEqual(info['policy'],VERSION)
        self.assertAlmostEqual(info['set_score_delta'],-.05)
        self.assertEqual(info['extra_style_bonus'],0)
        self.assertEqual(self.rows,original)
        self.assertEqual(self.params['_outfit_policy'],'complete-first-v1')

    def test_no_additional_registered_season_conflict_and_no_selection(self):
        self.items['direct']['season']=['summer']
        rows,_=order(self.rows,self.items,self.params,lambda *a:2,{})
        self.assertEqual(rows,self.rows)
        rows,info=order(self.rows,self.items,{**self.params,'style_ids':[]},lambda *a:2,{})
        self.assertEqual(rows,self.rows);self.assertIsNone(info)

    def test_neutral_unclassified_and_confirmed_other_are_separate(self):
        self.assertEqual(candidate_kind({'support':1,'status':'style_evidence'}),'direct')
        self.assertEqual(candidate_kind({'support':0,'status':'neutral_basic'}),'neutral')
        for status in ('held','unlabeled','undeterminable'):
            self.assertEqual(candidate_kind({'status':status}),'unconfirmed')
        for status in ('style_evidence','outside_supported'):
            self.assertEqual(candidate_kind({'support':0,'status':status}),'other_style')


if __name__=='__main__':unittest.main()
