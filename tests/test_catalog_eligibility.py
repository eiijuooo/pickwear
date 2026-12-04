"""Sold-item exclusion, false positives, isolated artifact and stale-state boundaries."""
import asyncio
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import unittest

from common.catalog_eligibility import classify, cached_ids
from api_gateway.closet import current_status, validate_items
from api_gateway.member_store import MemberError
from api_gateway.service import GatewayService, Work
from tools.thin_top_policy.harness import Memory


def item(name, sub='티셔츠', **kw):
    return {'item_id':'001','name':name,'sub_category_raw':sub,'slot':'top',
            'has_image':True,'curation_status':'approved','curation_reasons':[], 'is_bundle':False, **kw}


CONFIRMED = [('스포츠 브라 블랙','스포츠브라'),('풀샷브라','브라'),
    ('노와이어 브라','브라'),('코튼 팬티','속옷'),('드로즈 3팩','팬티'),
    ('보정속옷','상의'),('겨울 내복','상의'),('수영복','탑'),('비키니','탑'),
    ('래쉬가드 긴팔','래쉬가드'),('[3팩] 티셔츠','티셔츠'),('[2-PACK] 팬츠','팬츠'),
    ('점프수트','점프수트'),('Lingerie Slip Dress','원피스'),
    ('[SET] 후드집업 & 팬츠','후드집업')]


GENERAL = ['브라운 티셔츠','브라이어 지퍼 후디','러닝 반팔 티셔츠',
    '운동 후디','이너 슬림 긴팔 티셔츠','조거 팬츠','트랙 팬츠','바람막이',
    '아스키 캣 슬림핏 티셔츠','와플 써멀 롱슬리브','Dress Shirt White']


FALSE_PACKS = ['OFFSET BUTTON TOP','GUSSETFATIGUE JEAN','Rosette lace cami', 'CORSET T']


UNCERTAIN = ['브라캡 나시','HEART TRUNK SHORT PANTS','셋업 자켓','단품/2팩 니트',
             'AN WOOL LOOSE FIT BUTTON KNIT PANTS SET','(SET UP)니트 팬츠',
             '드레이프 핀턱 미디 스커트 팬츠 세트','[SET] 랩 스커트 레이어드 니트 팬츠']


class SaleUnitTests(unittest.TestCase):
    def test_full_rule_boundary_matrix(self):
        for name, sub in CONFIRMED:
            with self.subTest(name=name):
                self.assertEqual(classify(item(name, sub))['status'], 'excluded')
        for name in GENERAL:
            with self.subTest(name=name):
                self.assertEqual(classify(item(name))['status'], 'eligible')
        for name in FALSE_PACKS:
            with self.subTest(name=name):
                d=classify(item(name,is_bundle=True,curation_reasons=['bundle']))
                self.assertEqual(d['status'], 'eligible')
                self.assertEqual(d['reason'], 'bundle_substring_false_positive')
        for name in UNCERTAIN:
            with self.subTest(name=name):
                self.assertEqual(classify(item(name))['status'], 'review')


def test_all_nested_cached_ids_checked():
    assert set(cached_ids({'recommendations':[{'item_id':'001'}], 'pools':{'top':[{'product_id':'002'}]},
                          'current_item_ids':['003'], 'anchor_item_id':'004'}))=={'001','002','003','004'}


def test_old_cache_bypassed_without_deleting_user_state():
    state=Memory();state.set('old',{'recommendations':[{'item_id':'001'}]},60)
    svc=SimpleNamespace(state=state,catalog=SimpleNamespace(eligibility_blocked={'001':{'reason':'bra_underwear'}}))
    work=Work('eligibility-cache-test')
    assert asyncio.run(GatewayService.cache_get(svc,'old',work)) is None
    assert state.get('old')['recommendations'][0]['item_id']=='001'
    assert work.pipe.trace[-1]['note']=='catalog_eligibility_cache_bypass'


def test_saved_snapshot_preserved_but_edit_blocked():
    record={'snapshot':{'items':[{'item_id':'001','name':'saved underwear','price':19000}], 'total':19000}}
    original=copy.deepcopy(record)
    svc=SimpleNamespace(catalog=SimpleNamespace(version='v20261203-1600',items={},
        eligibility_blocked={'001':{'reason':'bra_underwear','message':'브라 판매 상품'}}))
    current=current_status(svc,record)
    assert current['snapshot']==original['snapshot'] and record==original
    assert current['current']['items'][0]['eligibility']['reason']=='bra_underwear'
    with unittest.TestCase().assertRaisesRegex(MemberError,'saved_items_removed_from_outfit_catalog'):
        validate_items(svc,['001'],{})


def test_isolated_candidate_rejected_in_production_and_labels_preserved():
    from tools.catalog_cleanup.environment import candidate_environment
    from tools.catalog_cleanup.build import DATA, RELEASE
    from tools.catalog_cleanup.audit import ROOT, read
    from rec_models.catalog import RecCatalog
    from common.style_policy import StyleStore
    if not (DATA/'index/current').exists():
        raise unittest.SkipTest('build full-catalog isolated derivative first')
    env=candidate_environment()
    with patch.dict(os.environ,{**env,'CATALOG_RUNTIME':'production'}):
        with unittest.TestCase().assertRaisesRegex(ValueError,'not_verified_published'):
            RecCatalog(DATA,ROOT/'persona/persona_registry.json')
    with patch.dict(os.environ,env):
        cat=RecCatalog(DATA,ROOT/'persona/persona_registry.json');store=StyleStore(cat)
        assert store.labels==read(RELEASE/'style-label-release.json')['items']
        assert not store.artifact['publication_approved']
        assert not set(cat.items)&set(cat.eligibility_blocked)
        assert '1685307' not in cat.items and '4404770' in cat.items


def load_tests(loader, tests, pattern):
    for name, function in list(globals().items()):
        if name.startswith('test_') and callable(function):
            tests.addTest(unittest.FunctionTestCase(function))
    return tests


if __name__=='__main__':
    unittest.main()
