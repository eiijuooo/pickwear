"""Review-only candidate boundaries; no provider, service or live state needed."""
from copy import deepcopy
import unittest

from api_gateway.outfit import build_outfit_sets, swap_outfit
from tools.goal_options_core import photo_match, priority_order, top_first, purpose_checks


def fixture(anchor_price=179000):
    items = {}
    for key, category, price in [('anchor', 'pants', anchor_price),
            ('t1', 'top', 15000), ('t2', 'top', 16000), ('t3', 'top', 17000), ('t4', 'top', 18000),
            ('o1', 'outer', 12000), ('o2', 'outer', 13000), ('o3', 'outer', 14000)]:
        items[key] = dict(item_id=key, name=key, category_l1=category, category_l2=category,
            price=price, color='khaki', fit='regular', gender='unisex', season=['fall'],
            length='long', sleeve='long' if category != 'pants' else 'none', thickness='normal',
            curation_status='approved', curation_reasons=[])
    candidates = [{'item_id': key, 'score': 1} for key in items]
    params = dict(user_id='offline-test', anchor_item_id='anchor', budget=200000,
        set_count=3, include_outer='auto', target_audience='men', season='fall')
    return items, candidates, params


class GoalOptionsTests(unittest.TestCase):
    def test_one_feature_priority_keeps_all_candidates_and_stable_ties(self):
        items, _, _ = fixture()
        items['t1']['category_l1'] = 'pants'; items['t1']['color'] = 'blue'
        items['t2']['category_l1'] = 'pants'; items['t2']['color'] = 'green'
        rows = [{'item_id': key, 'score': score} for key, score in [('t1', .99), ('anchor', .9), ('t2', .8)]]
        before = deepcopy(rows)
        ranked = priority_order(rows, items, 'color')
        self.assertEqual([r['item_id'] for r in ranked], ['anchor', 't2', 't1'])
        self.assertEqual({r['item_id'] for r in ranked}, {r['item_id'] for r in rows})
        self.assertEqual(rows, before)
        self.assertEqual(ranked[0]['score'], .9)

    def test_unreliable_color_is_unknown_not_a_match(self):
        items, _, _ = fixture(); items['anchor']['curation_reasons'] = ['color_mismatch']
        self.assertIsNone(photo_match(items['anchor'], 'color'))
        self.assertTrue(photo_match(items['anchor'], 'fit'))
        with self.assertRaises(ValueError): photo_match(items['anchor'], 'pocket')

    def test_tight_budget_secures_top_without_reserving_outer(self):
        items, candidates, params = fixture()
        before = deepcopy((items, candidates, params))
        self.assertEqual(build_outfit_sets(items, candidates, params)['sets'], [])
        result = top_first(items, candidates, params)
        self.assertEqual(len(result['sets']), 3)
        for rows in result['sets']:
            self.assertEqual({r['slot'] for r in rows}, {'top', 'bottom'})
            self.assertEqual([r['item_id'] for r in rows if r['locked']], ['anchor'])
            self.assertEqual(sum(r['price'] for r in rows), rows[0]['set_total_price'])
            self.assertLessEqual(rows[0]['set_total_price'], params['budget'])
            swap = swap_outfit(items, result['_pools'], {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top'})
            self.assertTrue(swap['alternatives'])
            for alternative in swap['alternatives']:
                self.assertEqual(items['anchor']['price'] + alternative['price'], alternative['set_total_price'])
        self.assertEqual((items, candidates, params), before)

    def test_affordable_outer_is_optional_unique_and_within_budget(self):
        items, candidates, params = fixture(88000)
        result = top_first(items, candidates, params)
        identifiers = [r['item_id'] for rows in result['sets'] for r in rows if not r['locked']]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertTrue(all(len(rows) == 3 for rows in result['sets']))
        self.assertTrue(all(sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= params['budget'] for rows in result['sets']))

    def test_explicit_outer_choice_and_unaffordable_top_are_not_overridden(self):
        items, candidates, params = fixture()
        for choice in ('yes', 'no'):
            explicit = {**params, 'include_outer': choice}
            self.assertEqual(top_first(items, candidates, explicit)['sets'], build_outfit_sets(items, candidates, explicit)['sets'])
        result = top_first(items, candidates, {**params, 'budget': 190000})
        self.assertEqual(result['sets'], [])
        self.assertEqual(result['budget_shortfall']['min_required'], 194000)
        with self.assertRaises(ValueError): top_first(items, candidates, {**params, 'anchor_item_id': 'o1'})

    def test_purpose_screen_preserves_unknowns_and_fixed_item_conflict(self):
        items, _, _ = fixture()
        rows = [{**items['t1'], 'slot': 'top'}, {**items['anchor'], 'slot': 'bottom'}]
        self.assertEqual(purpose_checks(rows, 'walk')['status'], 'pass')
        rows[1]['fit'] = 'slim'
        self.assertEqual(purpose_checks(rows, 'walk')['checks']['non_slim_pants'], False)
        rows[1]['fit'] = None
        self.assertEqual(purpose_checks(rows, 'walk')['status'], 'unknown')
        self.assertEqual(purpose_checks(rows[1:], 'walk')['status'], 'fail')


if __name__ == '__main__':
    unittest.main()
