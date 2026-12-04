"""Season behavior contracts: useful ordering without hard exclusion or new AI."""
import copy
import unittest
from api_gateway.outfit import build_outfit_sets, swap_outfit
from api_gateway.outfit_pool import make_pools, eligible
from api_gateway.outfit_season import assessment, STRONG, SUITABLE, UNKNOWN, CONFLICT
from search_engine.config import DEFAULT_MODES

P = {'user_id': 'season', 'budget': 200000, 'set_count': 3, 'target_audience': 'men',
     'include_outer': 'no', 'season': 'summer', 'anchor_item_id': 'pants'}


def item(key, price, category='top', sleeve='long', thickness='normal', kind='티셔츠'):
    return {'item_id': key, 'name': key, 'price': price, 'category_l1': category, 'category_l2': kind,
            'gender': 'unisex', 'season': ['summer', 'winter'], 'sleeve': sleeve, 'thickness': thickness,
            'color': 'black', 'curation_status': 'approved', 'curation_reasons': []}


def fixture():
    items = {'pants': item('pants', 179000, 'pants'),
             'short': item('short', 10000, sleeve='short'),
             'warm': item('warm', 18000, thickness='thick'),
             'knit': item('knit', 19000, kind='니트/스웨터'),
             'light': item('light', 12000, sleeve='short', thickness='thin')}
    candidates = [{'item_id': k, 'score': .99 if k == 'short' else .1} for k in items]
    return items, candidates


class SeasonTests(unittest.TestCase):
    def test_tags_alone_do_not_make_short_sleeve_a_winter_top(self):
        self.assertEqual(assessment(item('a', 10000, sleeve='short'), 'winter')['priority'], CONFLICT)
        self.assertEqual(assessment(item('a', 10000, thickness='thick'), 'summer')['priority'], CONFLICT)
        self.assertEqual(assessment(item('a', 10000, kind='니트/스웨터'), 'winter')['priority'], STRONG)
        self.assertEqual(assessment(item('a', 10000), 'summer')['priority'], SUITABLE)
        self.assertEqual(assessment(item('a', 10000), 'winter')['priority'], SUITABLE)
        self.assertEqual(assessment({'season': ['winter']}, 'winter')['priority'], UNKNOWN)
        cool_knit = {**item('cool', 10000, kind='니트/스웨터'), 'season': ['spring', 'summer']}
        self.assertEqual(assessment(cool_knit, 'winter')['priority'], UNKNOWN)

    def test_summer_and_winter_change_useful_first_top_and_swap_not_fixed_pants(self):
        items, candidates = fixture(); original = copy.deepcopy((items, candidates))
        for season, accepted in [('summer', {'short', 'light'}), ('winter', {'warm', 'knit'})]:
            p = {**P, 'season': season}; board = build_outfit_sets(items, candidates, p)
            self.assertIn(board['sets'][0][0]['item_id'], accepted)
            for rows in board['sets']:
                self.assertEqual([r['item_id'] for r in rows if r['locked']], ['pants'])
                self.assertEqual(sum(r['price'] for r in rows), rows[0]['set_total_price'])
                self.assertLessEqual(rows[0]['set_total_price'], P['budget'])
            rows = board['sets'][0]; top = rows[0]
            swapped = swap_outfit(items, board['_pools'], {**p, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top'})
            alternative = swapped['alternatives'][0]; self.assertIn(alternative['item_id'], accepted-{top['item_id']})
            self.assertEqual(alternative['delta_price'], alternative['price']-top['price'])
            self.assertEqual(alternative['set_total_price'], items['pants']['price']+alternative['price'])
        self.assertEqual((items, candidates), original)

    def test_supplements_affordable_warm_top_even_with_three_wrong_season_candidates(self):
        items, candidates = fixture()
        items['short2'] = item('short2', 11000, sleeve='short')
        rows = [{'item_id': k, 'raw': 1, 'role': 'anchor'} for k in ('short', 'light', 'short2')]
        pools = make_pools(rows, items, {**P, 'season': 'winter'}, {}, DEFAULT_MODES, anchor=items['pants'])
        self.assertTrue({'warm', 'knit'} <= {r['item_id'] for r in pools['top']})

    def test_budget_shortage_retains_fallback_and_reports_real_minimum(self):
        items, candidates = fixture(); items['warm']['price']=30000; items['knit']['price']=32000
        p = {**P, 'season': 'winter'}; board = build_outfit_sets(items, candidates, p)
        self.assertTrue(board['sets'])
        info=board['season_context']; self.assertEqual(info['suitable_top_count'], 0)
        self.assertEqual(info['minimum_budget'], 209000); self.assertGreater(info['fallback_sets'], 0)
        self.assertTrue(all(r['set_total_price'] <= P['budget'] for rows in board['sets'] for r in rows))

    def test_empty_initial_sample_can_still_use_affordable_catalog_top(self):
        items,_=fixture()
        board=build_outfit_sets(items,[],{**P,'season':'winter'})
        self.assertTrue(board['sets'])
        self.assertIn(board['sets'][0][0]['item_id'],{'warm','knit'})
        self.assertEqual(board['sets'][0][1]['item_id'],'pants')

    def test_fixed_season_conflict_stays_fixed_and_is_reported(self):
        items,candidates=fixture(); items['pants']['season']=['summer']
        board=build_outfit_sets(items,candidates,{**P,'season':'winter'})
        self.assertTrue(board['season_context']['anchor_conflict'])
        self.assertTrue(all(any(r['item_id']=='pants' and r['locked'] for r in rows) for rows in board['sets']))

    def test_unspecified_and_off_do_not_add_new_season_order_or_metadata(self):
        items,candidates=fixture()
        for params,modes in [({**P,'season':None},DEFAULT_MODES),(P,{**DEFAULT_MODES,'SEASON':'off'})]:
            board=build_outfit_sets(items,candidates,params,modes=modes)
            self.assertNotIn('season_context',board)
            self.assertNotIn('season_suitability',board['sets'][0][0])
            self.assertEqual(board['sets'][0][0]['item_id'],'short')

    def test_explicit_filter_and_price_ceiling_are_not_relaxed(self):
        items,_=fixture();items['warm']['season']=['winter']
        self.assertFalse(eligible(items['warm'],P,{**DEFAULT_MODES,'SEASON':'filter'}))
        self.assertFalse(eligible(items['warm'],P,DEFAULT_MODES,100))
