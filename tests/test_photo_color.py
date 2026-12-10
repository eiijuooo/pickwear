import base64
import io
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from search_engine.config import DEFAULT_MODES
from search_engine.engine import SearchEngine
from search_engine.filters import rank_candidates
from search_engine.photo_color import settings, enabled, product_family, ranking_context
from search_engine.photo_foreground import analyze
from search_engine.query_parser import parse_details
from tests.test_search_core import item


def photo(color=(36, 48, 80), background='white', chips=False):
    picture=Image.new('RGB',(160,180),background)
    draw=ImageDraw.Draw(picture); draw.rectangle((35,20,125,130),fill=color)
    if chips:
        for x in range(30,140,20):draw.ellipse((x,150,x+9,159),fill='red')
    out=io.BytesIO();picture.save(out,'PNG');return out.getvalue()


class PhotoColorTests(unittest.TestCase):
    def setUp(self):self.config=settings()

    def test_color_field_aliases_refinement_and_conflicts(self):
        for value in ('green','khaki','olive','moss','올리브'):
            self.assertEqual(product_family(item(color=value),self.config)['family'],'green')
        self.assertEqual(product_family(item(color='blue',name='니트 [인디고 블루]'),self.config)['family'],'navy')
        self.assertEqual(product_family(item(color='gray',name='니트 (차콜)'),self.config)['family'],'charcoal')
        self.assertEqual(product_family(item(color='gray'),self.config)['family'],'gray')
        self.assertIsNone(product_family(item(color='green',name='니트 [NAVY]'),self.config)['family'])
        self.assertIsNone(product_family(item(color='',name='브라운브랜드 니트'),self.config)['family'])
        self.assertIsNone(product_family(item(color='navy',name='니트 (4Color)'),self.config)['family'])
        self.assertIsNone(product_family(item(color='green',name='니트_12color'),self.config)['family'])
        self.assertIsNone(product_family(item(color='green',name='니트_4Color'),self.config)['family'])
        self.assertIsNone(product_family(item(color='green',curation_reasons=['color_mismatch']),self.config)['family'])

    def test_foreground_excludes_bottom_color_samples(self):
        result=analyze(photo(chips=True),self.config)
        self.assertEqual(result['family'],'navy')
        self.assertLess(result['crop_box'][3],150)
        self.assertFalse(result['crop_used_for_embedding'])
        self.assertFalse(result['garment_category_observed'])

    def test_ambiguous_and_nonwhite_inputs_abstain(self):
        self.assertEqual(analyze(photo(background='gray'),self.config)['status'],'uncertain')
        self.assertEqual(analyze(photo(color='white'),self.config)['status'],'uncertain')
        self.assertEqual(analyze(b'broken',self.config)['reason'],'image_analysis_unavailable')

    def rank(self,query='',used=('image',),extra=None):
        items={'001':item('001',color='navy',price=50000),
               '002':item('002',color='red',price=51000),
               '003':item('003',color='navy',price=70000),
               '004':item('004',color='navy',service_eligibility={'stages':{'search':False}})}
        if extra:items.update(extra)
        catalog=SimpleNamespace(items=items)
        parsed,_=parse_details(query)
        context=ranking_context(analyze(photo(),self.config),parsed,used,DEFAULT_MODES)
        candidates=[{'item_id':k,'vector_score':.51 if k=='002' else .5,'keyword_score':0} for k in items]
        return rank_candidates(candidates,catalog,parsed,DEFAULT_MODES,12,'vector','men',True,context,self.config)

    def test_bonus_only_preserves_other_colors_and_strict_limits(self):
        rows,details=self.rank('바지 6만원 이하')
        self.assertEqual([r['item_id'] for r in rows],['001','002'])
        self.assertAlmostEqual(rows[0]['score_components']['photo_color'],.02)
        self.assertEqual(rows[1]['score_components']['photo_color'],0)
        self.assertEqual(details['photo_conditions']['matched_candidates'],1)
        self.assertFalse(details['photo_conditions']['color_filter_applied'])

    def test_explicit_inclusion_exclusion_and_conflict_take_priority(self):
        for query in ('빨강 바지 6만원 이하','네이비는 빼고 바지','검정 바지 검정 제외'):
            rows,details=self.rank(query)
            self.assertFalse(details['photo_conditions']['applied'])
            self.assertTrue(all(r['score_components']['photo_color']==0 for r in rows))
        rows,_=self.rank('빨강 바지 6만원 이하')
        self.assertEqual([r['item_id'] for r in rows],['002'])

    def test_failed_photo_does_not_claim_application(self):
        rows,details=self.rank('바지 6만원 이하',used=('text',))
        self.assertEqual(details['photo_conditions']['ranking_status'],'photo_vector_not_used')
        self.assertFalse(details['photo_conditions']['applied'])

    def test_no_matching_color_retains_candidates_without_claiming_bonus(self):
        rows,details=self.rank('바지 6만원 이하',extra={'001':item('001',color='green')})
        self.assertEqual([r['item_id'] for r in rows],['002','001'])
        self.assertEqual(details['photo_conditions']['ranking_status'],'no_matching_candidate')
        self.assertFalse(details['photo_conditions']['applied'])
        self.assertTrue(all(r['score_components']['photo_color']==0 for r in rows))

    def test_text_category_priority_keeps_cardigans_despite_other_color_matches(self):
        rows,details=self.rank('가디건 6만원 이하',extra={
            '005':item('005',category_l1='outer',category_l2='가디건',color='red')})
        self.assertEqual([r['item_id'] for r in rows],['005'])
        self.assertFalse(details['photo_conditions']['category_filter_applied'])

    def test_missing_or_invalid_flag_defaults_off(self):
        for value in (None,'','enabled','false','off'):
            with patch.dict(os.environ,{},clear=True):
                if value is not None:os.environ['PHOTO_COLOR_RERANK']=value
                self.assertFalse(enabled())

    def test_text_only_has_no_photo_fields_or_changed_scores(self):
        catalog=SimpleNamespace(ids=[],items={'001':item()},index=None,version='test')
        payload={'query':'검정 바지','preference_mode':'style_v2'}
        with patch.dict(os.environ,{'PHOTO_COLOR_RERANK':'off'}):off=SearchEngine(catalog).search(payload)
        with patch.dict(os.environ,{'PHOTO_COLOR_RERANK':'on'}):on=SearchEngine(catalog).search(payload)
        self.assertNotIn('photo_conditions',on)
        self.assertEqual(off['results'],on['results'])
        self.assertEqual(off['parsed_query'],on['parsed_query'])

    def test_engine_off_is_identical_and_on_keeps_original_vector_input(self):
        calls=[]
        vector=np.zeros(768,dtype='float32');vector[0]=1
        class Index:
            def search(self,*args):return np.array([[.6]]),np.array([[0]])
        def image(body):calls.append(body);return vector
        ai=SimpleNamespace(embed_image=image,embedding_source='cache')
        catalog=SimpleNamespace(ids=['001'],items={'001':item(color='navy')},index=Index(),version='test')
        payload={'image_base64':base64.b64encode(photo()).decode(),'top_k':12}
        with patch.dict(os.environ,{'PHOTO_COLOR_RERANK':'off'}): off=SearchEngine(catalog,ai=ai,ai_disabled=False).search(payload)
        with patch.dict(os.environ,{'PHOTO_COLOR_RERANK':'on'}): on=SearchEngine(catalog,ai=ai,ai_disabled=False).search(payload)
        self.assertNotIn('photo_conditions',off)
        self.assertEqual(calls,[photo(),photo()])
        self.assertAlmostEqual(on['results'][0]['score']-off['results'][0]['score'],0)
        self.assertEqual(on['ai']['provider_calls'],0)
        self.assertEqual(on['photo_conditions']['category']['status'],'not_observed')
        self.assertFalse(on['photo_conditions']['category_filter_applied'])


if __name__=='__main__':unittest.main()
