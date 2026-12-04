"""Boundary and invariant tests for isolated ordering proposals, no services."""
from copy import deepcopy
import unittest

from tools.choice_tradeoff_core import (nearby_color, color_first, color_match,
    price_filter, max_inversion, long_first, replacement_top, long_top_match)


def item(key, similarity, color='blue', price=55000):
    return dict(item_id=key, vector_score=similarity, score=similarity,
        category_l1='pants', color=color, price=price, fit='regular', curation_reasons=[])


def alternative(key, sleeve='short', category='셔츠/블라우스'):
    return {'item_id': key, 'total': 194000, 'delta': -3890, 'remaining': 6000,
        'items': [{'item_id': key, 'slot': 'top', 'sleeve': sleeve,
            'category_l2': category, 'price': 15000, 'set_score': .6},
            {'item_id': 'fixed', 'slot': 'bottom', 'locked': True, 'price': 179000}]}


class ChoiceTradeoffTests(unittest.TestCase):
    def test_only_close_candidates_move_and_scores_are_unchanged(self):
        rows = [item('a', .91), item('b', .904, 'green'), item('c', .88, 'green')]
        frozen = deepcopy(rows)
        result = nearby_color(rows)
        self.assertEqual([r['item_id'] for r in result], ['b', 'a', 'c'])
        self.assertLessEqual(max_inversion(rows, result), .01)
        self.assertEqual({r['item_id']: r for r in rows}, {r['item_id']: r for r in result})
        self.assertEqual(rows, frozen)
        self.assertEqual([r['item_id'] for r in color_first(rows)], ['b', 'c', 'a'])

    def test_adjacent_gaps_do_not_chain_into_a_large_jump(self):
        rows = [item('a', .90), item('b', .894), item('c', .886, 'khaki')]
        self.assertEqual(nearby_color(rows), rows)
        boundary = [item('a', .90), item('b', .89, 'green')]
        self.assertEqual(nearby_color(boundary)[0]['item_id'], 'b')

    def test_unknown_color_not_treated_as_known_match(self):
        rows = [item('unknown', .90, 'khaki'), item('known', .898, 'green')]
        rows[0]['curation_reasons'] = ['color_mismatch']
        self.assertIsNone(color_match(rows[0]))
        self.assertEqual(nearby_color(rows)[0]['item_id'], 'known')

    def test_price_is_explicit_inclusive_and_never_outfit_budget(self):
        rows = [item('expensive', .90, 'green', 223500), item('edge', .88, 'green', 55300)]
        self.assertEqual(price_filter(rows), rows)
        self.assertEqual([r['item_id'] for r in price_filter(rows, 55300)], ['edge'])
        self.assertEqual(price_filter(rows, 55299), [])
        self.assertEqual(nearby_color(price_filter(rows, 100000))[0]['item_id'], 'edge')
        with self.assertRaises(ValueError): price_filter(rows, -1)

    def test_invalid_similarity_order_or_window_is_rejected(self):
        with self.assertRaises(ValueError): nearby_color([item('a', .8), item('b', .9)])
        with self.assertRaises(ValueError): nearby_color([item('a', float('nan'))])
        with self.assertRaises(ValueError): nearby_color([], -1)

    def test_long_priority_requires_explicit_request_and_keeps_whole_responses(self):
        rows = [alternative('tank', 'sleeveless'), alternative('knit', 'long', '니트/스웨터'),
            alternative('shirt', 'long'), alternative('tee', 'long', '반팔 티셔츠')]
        original = deepcopy(rows)
        self.assertEqual(long_first(rows), rows)
        ranked = long_first(rows, requested=True)
        self.assertEqual([r['item_id'] for r in ranked], ['knit', 'shirt', 'tank', 'tee'])
        self.assertEqual({r['item_id']: r for r in ranked}, {r['item_id']: r for r in rows})
        self.assertEqual(rows, original)
        for r in ranked:
            self.assertEqual(sum(i['price'] for i in r['items']), r['total'])

    def test_no_matching_or_unknown_alternative_does_not_invent_one(self):
        rows = [alternative('tank', 'sleeveless'), alternative('unknown', None)]
        self.assertIsNone(long_top_match(replacement_top(rows[1])))
        self.assertEqual(long_first(rows, True), rows)
        self.assertEqual(long_first([], True), [])


if __name__ == '__main__':
    unittest.main()
