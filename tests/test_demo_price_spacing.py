from search_engine.query_parser import parse_details


QUERIES=[
    '이 사진처럼 통이 넉넉하고 일자로 떨어지는 검정 바지를 찾고 있어요. 6만 원 이하로 보고 싶어요.',
    '이 사진처럼 통이 넉넉하고 옆에 큰 주머니가 있는 바지를 찾고 있어요. 색은 검정으로, 6만 원 이하였으면 좋겠어요.',
    '검정 바지 6만원 이하','검정 바지 60000원 이하',
]
def test_explicit_price_even_with_unit_spacing(query):
    p,spans=parse_details(query)
    assert p['price_max']==60000 and p['sources']['price_max']=='rule'
    assert p['colors']==['black'] and p['category_l1']=='pants'
    assert '6만' not in p['residual'] and '60000' not in p['residual']
    assert any(field=='price' for _,_,field in spans)


def test_other_existing_price_forms(query,lo,hi):
    p,_=parse_details(query)
    assert (p['price_min'],p['price_max'])==(lo,hi)


def run():
    for query in QUERIES:test_explicit_price_even_with_unit_spacing(query)
    for args in [('3만 원 ~ 6만 원 바지',30000,60000),('6만 원대 바지',60000,69999),('6만 원 이상 바지',60000,None)]:test_other_existing_price_forms(*args)
