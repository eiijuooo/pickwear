import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from common.product_presentation import load
from common.style_artifact import digest
from common.style_policy import StyleStore
from api_gateway.outfit_pool import eligible
from api_gateway.outfit import build_outfit_sets, OutfitError
from search_engine.config import DEFAULT_MODES
from tests.test_search_core import item


class ProductPresentationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.cat=SimpleNamespace(version='v20261125-0215',manifest={'verified':True},items={
            'pack':item('pack',name='[3팩] shirt',category_l1='top',price=19900,is_bundle=False,
                        source_image_url='https://example.test/exact-option',price_checked_at='2026-10-28')})
        i=self.cat.items['pack']
        self.doc={'approved':False,'version':'unit-r1','catalog_version':self.cat.version,
            'catalog_manifest_sha256':digest(self.cat.manifest),'entries':{'pack':{
                **{k:i[k] for k in ('item_id','name','source_image_url','price_checked_at')},
                'purchase_count':3,'purchase_price':19900,'image_role':'product_information_not_garment',
                'image_sha256':'a'*64,'source_record_sha256':'b'*64}}}
        self.path=Path(self.temp.name)/'presentation.json'

    def admit(self, runtime='isolated'):
        self.path.write_text(json.dumps(self.doc),encoding='utf8')
        with patch.dict(os.environ,{'PRODUCT_PRESENTATION_RUNTIME':runtime,'PRODUCT_PRESENTATION_PATH':str(self.path),
            'PRODUCT_PRESENTATION_SHA256':hashlib.sha256(self.path.read_bytes()).hexdigest()}):load(self.cat)

    def test_full_price_and_original_fields_preserved_outfit_rejects(self):
        original=copy.deepcopy(self.cat.items['pack']);p={'budget':30000,'target_audience':'all'}
        self.assertTrue(eligible(original,p,DEFAULT_MODES))
        self.admit();i=self.cat.items['pack']
        self.assertEqual({k:i[k] for k in original},original)
        self.assertEqual(i['purchase_unit']['count'],3);self.assertEqual(i['price'],19900)
        self.assertFalse(eligible(i,p,DEFAULT_MODES))
        with self.assertRaisesRegex(OutfitError,'invalid_anchor_item'):
            build_outfit_sets(self.cat.items,[],{**p,'anchor_item_id':'pack'})
        with self.assertRaises(OutfitError):build_outfit_sets(self.cat.items,[{'item_id':'pack','score':1}],p)

    def test_exact_catalog_option_and_price_guard(self):
        for field,value in [('purchase_price',6633),('source_image_url','https://example.test/other')]:
            old=self.doc['entries']['pack'][field];self.doc['entries']['pack'][field]=value
            with self.assertRaisesRegex(ValueError,'item_mismatch'):self.admit()
            self.doc['entries']['pack'][field]=old
        self.assertNotIn('purchase_unit',self.cat.items['pack'])

    def test_unapproved_production_and_context_change(self):
        with self.assertRaisesRegex(ValueError,'unapproved'):self.admit('production')
        with patch.dict(os.environ,{'STYLE_LABEL_PATH':'','STYLE_LABEL_DELTA_PATH':''}):store=StyleStore(self.cat)
        before=store.context({'style_ids':[]});self.admit()
        self.assertNotEqual(before,store.context({'style_ids':[]}))
        self.assertIn('presentation_version',store.context({'style_ids':[]}))

    def test_individual_human_outfit_exclusion_preserves_search_and_label_data(self):
        i=item('shirt',name='reviewed shirt',category_l1='top',price=19000,
               source_image_url='https://example.test/shirt')
        self.cat.items['shirt']=copy.deepcopy(i)
        self.doc['outfit_exclusions']={'shirt':{
            'item_id':'shirt','name':i['name'],'source_image_url':i['source_image_url'],
            'reason':'human_review_outfit_unsuitable','review_card_id':'outfit:women-casual',
            'image_sha256':'c'*64,'human_review_sha256':'d'*64}}
        self.admit();after=self.cat.items['shirt']
        self.assertEqual({k:after[k] for k in i},i)
        self.assertNotIn('purchase_unit',after)
        self.assertFalse(eligible(after,{'budget':200000,'target_audience':'women'},DEFAULT_MODES))
        self.assertIn('shirt',self.cat.items)
        with self.assertRaisesRegex(OutfitError,'invalid_anchor_item'):
            build_outfit_sets(self.cat.items,[],{'budget':200000,'anchor_item_id':'shirt'})
        self.doc['outfit_exclusions']['shirt']['source_image_url']='https://example.test/other'
        with self.assertRaisesRegex(ValueError,'exclusion_identity_mismatch'):self.admit()


if __name__=='__main__':unittest.main()
