"""Explicit negation cannot become an inclusion or an invisible relaxation."""
import unittest
from types import SimpleNamespace
from search_engine.query_parser import parse_query, parse_details
from search_engine.config import DEFAULT_MODES
from search_engine.filters import rank_candidates
from search_engine.intent import merge_ai, request_contract
from search_engine.retrieval import query_tokens
from tests.test_search_core import item


class ColorIntentTests(unittest.TestCase):
    def test_exclude_and_include(self):
        p=parse_query('검정 말고 네이비 바지 6만원 이하')
        self.assertEqual(p['colors'],['navy'])
        self.assertEqual(p['excluded_colors'],['black'])
        self.assertEqual(p['price_max'],60000)
        self.assertEqual(p['category_l1'],'pants')

    def test_khaki_is_not_positive(self):
        p=parse_query('카키는 빼고 주말에 편하게 입을 바지')
        self.assertEqual(p['colors'],[])
        self.assertEqual(p['excluded_colors'],['khaki'])

    def test_permission_and_uncertain_are_not_reversed(self):
        for query in ('검정이 아니어도 괜찮아요','카키는 빼지 말고 바지','카키는 빼고싶은지 모르겠어','검정은 싫은지 모르겠어요'):
            p=parse_query(query)
            self.assertEqual(p['colors'],[],query)
            self.assertEqual(p['excluded_colors'],[],query)
            self.assertTrue(p['color_notices'],query)
            self.assertEqual(merge_ai(p,{'colors':['black','khaki']})['colors'],[])
            _,schema=request_contract(p)
            self.assertNotIn('colors',schema['properties']['conditions']['items']['properties']['field']['enum'])

    def test_coordinated_exclusion_and_exact_tokens(self):
        p=parse_query('검정과 카키는 제외하고 네이비 바지')
        self.assertEqual(p['excluded_colors'],['black','khaki'])
        self.assertEqual(p['colors'],['navy'])
        p,spans=parse_details('검정 말고 네이비 바지')
        self.assertNotIn('검정',query_tokens(p,spans,DEFAULT_MODES,item()))
        self.assertEqual(parse_query('카키는 빼지 말고 바지')['category_l1'],'pants')

    def test_a4_cannot_reintroduce_excluded_color(self):
        p=parse_query('카키는 빼고 편한 바지')
        actual=merge_ai(p,{'colors':['khaki'],'fit':'over'})
        self.assertEqual(actual['colors'],[])
        self.assertEqual(actual['fit'],'over')
        self.assertEqual(actual['excluded_colors'],['khaki'])

    def test_strict_filters_do_not_relax_when_few_results(self):
        p=parse_query('검정 말고 네이비 남성 바지 6만원 이하')
        catalog=SimpleNamespace(items={str(i):item(str(i),**v) for i,v in enumerate([
            {'color':'navy','price':60000},{'color':'black'},{'color':'khaki'},
            {'color':'navy','price':60001},{'color':'navy','gender':'women'},
            {'color':'navy','category_l1':'top'},{'color':'navy','gender':'unisex'}])})
        rows,meta=rank_candidates([{'item_id':k,'vector_score':.5,'keyword_score':0} for k in catalog.items],catalog,p,DEFAULT_MODES,30,'vector')
        self.assertEqual({r['item_id'] for r in rows},{'0','6'})
        self.assertEqual(meta['relaxed'],[])
        self.assertEqual(meta['conditions']['filters']['excluded_colors'],['black'])

    def test_conflict_returns_empty_explained(self):
        p=parse_query('카키는 빼고 카키 바지')
        rows,meta=rank_candidates([{'item_id':'a','vector_score':1,'keyword_score':0}],SimpleNamespace(items={'a':item('a',color='khaki')}),p,DEFAULT_MODES,10,'vector')
        self.assertEqual(rows,[])
        self.assertEqual(meta['conditions']['conflicts'][0]['colors'],['khaki'])


if __name__=='__main__':unittest.main()
