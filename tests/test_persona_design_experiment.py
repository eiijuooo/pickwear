"""Proposal-only calculations; no application policy or service changes."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from persona_design_experiments import band_order, evidence, hard_filter

BOUNDS = {'test': {'low': 30000, 'count': 20}}


def item(key='a', price=30000, score=1, **changes):
    return {'item_id': key, 'price': price, 'list_price': 50000,
            'discount_rate': (50000-price)/50000, 'score': score,
            'category_l2': 'test', 'category_l1': 'top', 'gender': 'unisex',
            'fit': 'regular', 'color': 'black', 'material': ['cotton'],
            'curation_reasons': [], **changes}


def test_price_boundary_is_inclusive_and_unrelated_types_do_not_change_evidence():
    a = item(); b = deepcopy(a); b['persona_scores'] = {'some_other_type': 999}
    assert evidence(a, 'lower_price', BOUNDS) == evidence(b, 'lower_price', BOUNDS)
    assert evidence(a, 'lower_price', BOUNDS)['score'] == 1
    assert evidence(item(price=30001), 'lower_price', BOUNDS)['score'] == 0


def test_unconfirmed_price_population_and_bundle_do_not_match():
    for row, bounds in [(item(), {'test': {'low': None}}),
                        (item(is_bundle=True), BOUNDS),
                        (item(curation_reasons=['category_mismatch']), BOUNDS)]:
        assert evidence(row, 'lower_price', bounds)['match'] is None
        assert evidence(row, 'lower_price', bounds)['score'] == 0


def test_discount_integer_boundary_and_invalid_price():
    assert evidence(item(price=35000), 'discount', BOUNDS)['match'] is True
    assert evidence(item(price=35001), 'discount', BOUNDS)['match'] is False
    assert evidence(item(list_price=None), 'discount', BOUNDS)['match'] is None


def test_material_missing_is_not_no_match_and_duplicate_does_not_double_score():
    assert evidence(item(material=[]), 'material', BOUNDS)['match'] is None
    assert evidence(item(material=['cotton']), 'material', BOUNDS)['match'] is False
    assert evidence(item(material=['wool', 'wool']), 'material', BOUNDS)['score'] == 1
    assert evidence(item(material=['leather'], name='비건레더 보머'), 'material', BOUNDS, ('leather',))['match'] is None


def test_zero_evidence_preserves_original_order():
    rows = [item('z', score=1), item('b', score=.99), item('a', score=.98)]
    assert [r['item_id'] for r in band_order(rows, 'material', BOUNDS)] == ['z','b','a']


def test_no_positive_relevance_preserves_order():
    rows = [item('z', score=0), item('a', price=10000, score=0)]
    assert [r['item_id'] for r in band_order(rows, 'lower_price', BOUNDS)] == ['z','a']


def test_band_does_not_chain_and_candidate_set_is_unchanged():
    rows = [item('a', price=40000, score=1), item('b', price=20000, score=.98),
            item('c', price=10000, score=.96)]
    result = band_order(rows, 'lower_price', BOUNDS)
    assert [r['item_id'] for r in result] == ['b','a','c']
    assert {r['item_id'] for r in rows} == {r['item_id'] for r in result}


def test_explicit_constraints_do_not_relax_to_fill_results():
    rows = [item('ok'), item('price', price=30001), item('women', gender='women'),
            item('fit', fit='over'), item('color', color='white'),
            item('uncertain', curation_reasons=['color_mismatch'])]
    assert [r['item_id'] for r in hard_filter(rows, 30000, fit='regular', colors=['black'])] == ['ok']


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(fn) for name, fn in globals().items()
                              if name.startswith('test_') and callable(fn))


if __name__ == '__main__':
    unittest.main()
