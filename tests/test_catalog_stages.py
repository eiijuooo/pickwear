"""r4 admission boundaries, no legacy policy or price/label mutation."""
import asyncio
import copy
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from common.catalog_eligibility import classify, POLICY_VERSION, blocked
from common.catalog_stages import VERSION, stages, attach, allowed
from common.schema import RecommendRequest
from rec_models.candidate_service import eligible
from api_gateway.outfit_pool import eligible as outfit_eligible
from api_gateway.service import GatewayService, Work
from api_gateway import outfit_service, closet
from api_gateway.member_store import MemberError
from api_gateway.wishlist import admission
from search_engine.filters import rank_candidates
from search_engine.query_parser import parse_details
from search_engine.config import DEFAULT_MODES
from tools.thin_top_policy.harness import Memory
from tests.test_catalog_eligibility import item


def row(name='[3팩] 기본 티셔츠', **kwargs):
    return item(name, price=19900, gender='unisex', category_l1='top', category_l2='반팔티셔츠',
                color='white', fit='regular', season=['summer'], registered_at=None, **kwargs)


def catalog(r):
    decision=classify(r,VERSION);cat=SimpleNamespace(items={r['item_id']:r},eligibility_blocked={})
    attach(cat,{r['item_id']:{'stages':stages(decision)}},{r['item_id']:decision})
    return cat


class StageAdmissionTests(unittest.TestCase):
    def test_pack_search_only_and_legacy_unchanged(self):
        r=row();self.assertEqual(classify(r,POLICY_VERSION)['status'],'excluded')
        cat=catalog(r)
        self.assertTrue(allowed(r,'search'));self.assertFalse(allowed(r,'label'))
        self.assertEqual(r['purchase_unit']['count'],3);self.assertEqual(r['price'],19900)
        self.assertIsNone(blocked(cat,'001','search'));self.assertIsNotNone(blocked(cat,'001','anchor'))
        self.assertIsNone(admission(SimpleNamespace(catalog=cat),'001'))

    def test_pack_does_not_override_other_reasons(self):
        for name,sub in [('[2PACK] 스포츠 브라','스포츠브라'),('[2PACK] 드라이 런닝','런닝'),
                         ('[2PACK] 스윔 쇼츠','팬츠'),('[2PACK] 요가복 팬츠','부츠컷'),
                         ('[2PACK] 셔츠+free cropped tee','셔츠'),('[2Pcs SET] 반팔 롱슬리브','티셔츠')]:
            with self.subTest(name=name):
                r=row(name);r['sub_category_raw']=sub
                self.assertNotEqual(classify(r,VERSION)['status'],'eligible')

    def test_dedicated_and_general_boundaries(self):
        for name in ('컴프레션 하프집업','요가복 필라테스 쇼츠'):
            self.assertEqual(classify(row(name),VERSION)['status'],'excluded')
        for name in ('요가 베어 스웨트셔츠','[짐웨어] 와이드 스웨트 팬츠','헬스 버뮤다 반바지','러닝 티셔츠','브라운 이너 슬림 티'):
            self.assertEqual(classify(row(name),VERSION)['status'],'eligible')
        self.assertEqual(classify(row('스커트 레이어링 바이커 숏츠',slot_override=None) | {'slot':'bottom'},VERSION)['status'],'review')

    def test_recommend_and_outfit_deny_but_search_rerank_allows(self):
        r=row();cat=catalog(r);request=RecommendRequest(user_id='stage-test')
        self.assertNotIn('001',eligible(cat,request,DEFAULT_MODES))
        self.assertIn('001',eligible(cat,request,DEFAULT_MODES,'search'))
        self.assertFalse(outfit_eligible(r,{'budget':200000},DEFAULT_MODES))
        parsed,_=parse_details('티셔츠')
        for mode in ('keyword','vector'):
            rows,_=rank_candidates([{'item_id':'001','keyword_score':1,'vector_score':1}],cat,parsed,DEFAULT_MODES,30,mode)
            self.assertEqual(rows[0]['item_id'],'001')

    def test_recommend_cache_bypass_retains_original(self):
        cat=catalog(row());state=Memory();cached={'recommendations':[{'item_id':'001'}]}
        state.set('old',cached,60);svc=SimpleNamespace(catalog=cat,state=state)
        self.assertIsNone(asyncio.run(GatewayService.cache_get(svc,'old',Work('check'))))
        self.assertEqual(state.get('old'),cached)

    def test_anchor_and_stale_swap_rejected_before_dependencies(self):
        cat=catalog(row());svc=SimpleNamespace(catalog=cat)
        with self.assertRaisesRegex(Exception,'catalog_item_ineligible'):
            asyncio.run(outfit_service.budget_set(svc,{'anchor_item_id':'001'},Work('anchor')))
        with self.assertRaisesRegex(Exception,'catalog_item_ineligible'):
            asyncio.run(outfit_service.swap(svc,{'item_ids':['001']},Work('swap')))

    def test_forged_stage_metadata_rejected(self):
        r=row();d=classify(r,VERSION);cat=SimpleNamespace(items={'001':r})
        with self.assertRaisesRegex(ValueError,'stage_policy_mismatch'):
            attach(cat,{'001':{'stages':dict.fromkeys(stages(d),True)}},{'001':d})

    def test_soldout_separate_from_permanent_exclusion_and_snapshot(self):
        r=row('일반 티셔츠');cat=catalog(r);d=classify(r,VERSION)
        r['product_url']='https://example.test/product/001'
        availability={'001':{'item_id':'001','name':r['name'],'product_url':r['product_url'],
            'status':'sold_out','checked_at':'2026-12-08T20:00:00+09:00','evidence_sha256':'a'*64}}
        attach(cat,{'001':{'stages':stages(d)}},{'001':d},availability)
        self.assertIsNone(blocked(cat,'001'));self.assertIsNotNone(blocked(cat,'001','outfit'))
        self.assertTrue(allowed(r,'label'));self.assertFalse(allowed(r,'search'))
        self.assertFalse(outfit_eligible(r,{'budget':200000},DEFAULT_MODES))
        self.assertIsNotNone(admission(SimpleNamespace(catalog=cat),'001'))
        original={'snapshot':{'items':[{'item_id':'001','price':19900}]}}
        cat.version='test'
        status=closet.current_status(SimpleNamespace(catalog=cat),original)
        self.assertEqual(status['snapshot'],original['snapshot'])
        self.assertEqual(status['current']['items'][0]['eligibility']['reason'],'temporarily_unavailable')


if __name__=='__main__':unittest.main()
