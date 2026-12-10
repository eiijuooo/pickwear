"""Contract, attribution, strict conditions and shared AI limits; no paid calls."""
import base64
import os
import time
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import AIPolicy,request_policy
from search_engine.engine import SearchEngine
from search_engine.photo_color import settings, product_family
from search_engine.photo_attributes import observe, context, contribution
from search_engine.photo_contract import PROMPT,SCHEMA
from search_engine.query_parser import parse_details
from search_engine.config import DEFAULT_MODES
from search_engine.filters import rank_candidates
from tests.test_ai_gateway import Ledger, CONFIG
from tests.test_photo_color import photo
from tests.test_search_core import item

VALUE={'single_garment':True,'category':'knit_sweater','primary_color':'navy','neckline':'henley',
       'evidence':{'category':'knit','color':'navy body','neckline':'partial button placket'}}


class PhotoAttributeTests(unittest.TestCase):
    def setUp(self):
        self.config=settings();self.ai=SimpleNamespace(observe_photo=lambda *a:VALUE)

    def ctx(self,query='',used=('image',)):
        parsed,_=parse_details(query)
        return context(observe(self.ai,photo(),self.config),parsed,used,DEFAULT_MODES,self.config),parsed

    def test_photo_knit_filter_and_explicit_text_category_priority(self):
        ctx,parsed=self.ctx();self.assertTrue(ctx['category_filter_applied'])
        items={'knit':item('knit',category_l1='top',category_l2='니트/스웨터',color='navy',name='헨리넥 니트'),
               'mismapped':item('mismapped',category_l1='top',category_l2='니트/스웨터',name='라운드 니트 오버 가디건'),
               'pants':item('pants',color='navy'),
               'cardigan':item('cardigan',category_l1='outer',category_l2='가디건',color='navy')}
        candidates=[{'item_id':k,'vector_score':.7,'keyword_score':0} for k in items]
        def rank(ctx,parsed):return rank_candidates(candidates,SimpleNamespace(items=items),parsed,DEFAULT_MODES,12,'vector','men',True,ctx,self.config)[0]
        self.assertEqual([r['item_id'] for r in rank(ctx,parsed)],['knit'])
        ctx,parsed=self.ctx('가디건');self.assertFalse(ctx['category_filter_applied']);self.assertFalse(ctx['shape_comparable'])
        rows=rank(ctx,parsed);self.assertEqual([r['item_id'] for r in rows],['cardigan'])
        self.assertEqual(rows[0]['score_components']['photo_neckline'],0)

    def test_color_only_adds_and_known_conflicting_neck_never_gets_color_boost(self):
        ctx,_=self.ctx()
        matched=item(color='navy',name='헨리넥',category_l2='니트/스웨터')
        conflict={**matched,'name':'브이넥'}
        self.assertEqual(contribution(matched,ctx,self.config)[:2],(.08,.03))
        self.assertEqual(contribution(conflict,ctx,self.config)[:2],(0,0))
        self.assertEqual(contribution({**matched,'name':'레이어드 니트'},ctx,self.config)[:2],(.04,0))
        self.assertEqual(contribution({**matched,'color':'red'},ctx,self.config)[:2],(0,.03))
        self.assertIsNone(product_family({**matched,'name':'니트5COL'},self.config)['family'])

    def test_explicit_color_priority_and_photo_failure_never_claim_color_bonus(self):
        for query,used in [('검정 니트 6만원 이하',('image',)),('네이비 제외 니트',('image',)),('니트',('text',))]:
            ctx,_=self.ctx(query,used)
            c,_,_=contribution(item(color='navy',name='헨리넥',category_l2='니트/스웨터'),ctx,self.config)
            self.assertEqual(c,0)
        with patch.object(self.ai,'observe_photo',side_effect=AIUnavailable('ai_call_limit')):
            obs=observe(self.ai,photo(),self.config)
        self.assertEqual(obs['reason'],'photo_analysis_unavailable');self.assertIsNone(obs['category']['value'])

    def test_uncertain_back_view_does_not_invent_color_or_neck(self):
        self.ai.observe_photo=lambda *a:{**VALUE,'primary_color':'uncertain','neckline':'uncertain'}
        ctx,_=self.ctx();self.assertTrue(ctx['category_filter_applied'])
        self.assertIsNone(ctx['family']);self.assertIsNone(ctx['neckline']['value'])

    def test_image_observation_cache_and_existing_request_limit(self):
        calls=[];ledger=Ledger()
        gateway=Gateway(ledger,CONFIG,lambda *a:calls.append(a[0]) or VALUE)
        with request_policy(AIPolicy('photo-contract',frozenset({'A4'}),time.time()+5,max_calls=1)):
            self.assertEqual(gateway.observe_photo(photo(),PROMPT,SCHEMA),VALUE)
            self.assertEqual(gateway.observe_photo(photo(),PROMPT,SCHEMA),VALUE)
            with self.assertRaises(AIUnavailable):gateway.observe_photo(photo(color='green'),PROMPT,SCHEMA)
        self.assertEqual(calls,['generate_photo']);gateway.close()

    def test_invalid_target_abstains_without_name_or_id_fallback(self):
        self.ai.observe_photo=lambda *a:{**VALUE,'single_garment':False}
        result=observe(self.ai,photo(),self.config)
        self.assertEqual(result['reason'],'target_garment_ambiguous')
        self.assertIsNone(result['family']);self.assertIsNone(result['category']['value'])


if __name__=='__main__':unittest.main()
