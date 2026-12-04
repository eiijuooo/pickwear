import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from common.search_colors import load, colors, REGISTERED_VERSION
from common.style_artifact import digest
from common.style_policy import StyleStore
from search_engine.query_parser import parse_query
from search_engine.filters import rank_candidates
from search_engine.config import DEFAULT_MODES
from tests.test_search_core import item


class SearchColorReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.cat=SimpleNamespace(version='v20261125-0215',manifest={'verified':True},items={
            'reviewed':item('reviewed',color='green',source_image_url='https://example.test/one'),
            'other-green':item('other-green',color='green'),
            'navy':item('navy',color='navy'),
            'unknown':item('unknown',color='')})
        self.doc={'version':'review-r1','catalog_version':self.cat.version,
            'catalog_manifest_sha256':digest(self.cat.manifest),'approved':False,
            'entries':{'reviewed':{'item_id':'reviewed','registered_color':'green',
                'source_image_url':'https://example.test/one','additional_search_colors':['khaki'],
                'image_sha256':'a'*64,'review_record_sha256':'b'*64}}}
        self.path=Path(self.temp.name)/'colors.json'

    def admit(self, runtime='isolated'):
        self.path.write_text(json.dumps(self.doc),encoding='utf8')
        with patch.dict(os.environ,{'SEARCH_COLOR_RUNTIME':runtime,'SEARCH_COLOR_REVIEW_PATH':str(self.path),
            'SEARCH_COLOR_SHA256':hashlib.sha256(self.path.read_bytes()).hexdigest()}):load(self.cat)

    def rank(self, query):
        rows=[{'item_id':k,'vector_score':.5,'keyword_score':0} for k in self.cat.items]
        return rank_candidates(rows,self.cat,parse_query(query),DEFAULT_MODES,30,'vector','men',True)

    def test_exact_item_alias_include_exclude_and_original_preserved(self):
        self.admit()
        self.assertEqual(self.cat.items['reviewed']['color'],'green')
        self.assertEqual(colors(self.cat.items['other-green']),{'green'})
        self.assertEqual([r['item_id'] for r in self.rank('카키 바지')[0]],['reviewed'])
        rows,meta=self.rank('카키는 빼고 바지')
        self.assertEqual({r['item_id'] for r in rows},{'other-green','navy'})
        self.assertEqual(meta['conditions']['color_basis'],'registered_main_and_reviewed_item_family')

    def test_green_navy_unchanged_conflict_empty(self):
        original={q:self.rank(q)[0] for q in ('초록 바지','네이비 바지')}
        self.admit()
        for query,expected in original.items():self.assertEqual(self.rank(query)[0],expected)
        self.assertEqual(self.rank('카키는 빼고 카키 바지')[0],[])
        # Retaining the registered green also means explicit green exclusion wins.
        self.assertEqual(self.rank('초록 말고 카키 바지')[0],[])

    def test_production_rejects_unapproved_and_versions_images(self):
        with self.assertRaisesRegex(ValueError,'unapproved'):self.admit('production')
        for key,value in [('catalog_version','wrong'),('catalog_manifest_sha256','0'*64)]:
            original=self.doc[key];self.doc[key]=value
            with self.assertRaises(ValueError):self.admit()
            self.doc[key]=original
        self.doc['entries']['reviewed']['source_image_url']='https://example.test/another-option'
        with self.assertRaisesRegex(ValueError,'item_or_image'):self.admit()
        self.assertNotIn('search_color_evidence',self.cat.items['reviewed'])

    def test_off_by_default_and_new_context_invalidates_style_cache(self):
        with patch.dict(os.environ,{},clear=True):load(self.cat)
        self.assertEqual(self.cat.search_color_version,REGISTERED_VERSION)
        with patch.dict(os.environ,{'STYLE_LABEL_PATH':''}):store=StyleStore(self.cat)
        old=store.context({'style_ids':[]})
        self.admit();new=store.context({'style_ids':[]})
        self.assertNotEqual(old,new)
        self.assertIn('search_color_version',new)


if __name__=='__main__':unittest.main()
