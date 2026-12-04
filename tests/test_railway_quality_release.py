import copy
import unittest
from tools.railway_quality.release import promote


class RailwayQualityReleaseTests(unittest.TestCase):
    def setUp(self):
        self.base={'items':{'old':{'human_status':'reviewed','publication':'accepted_human','observations':{'x':'present'}}},'source_records':{'a':'original'},'held':{'prior-hold':{}}}
        self.delta={'items':{'new':{'observations':{'x':'absent'},'human_status':'unreviewed'},'auto':{'observations':{'x':'present'},'human_status':'unreviewed'}},'source_records':{'b':'new-raw'},'held':{'held':{}}}
        self.cards=[{'item_id':i,'observation_sha256':'a','original_image_sha256':'b','policy_sha256':'c','label_candidate_sha256':'d'} for i in ('new','held')]
        self.review={'source':'human_explicit_choices','reviewer':'synthetic-unit-fixture','decisions':[{**c,'decision':'okay'} for c in self.cards]}

    def test_metadata_promotion_preserves_original_and_unreviewed_state(self):
        before=copy.deepcopy(self.base);result=promote(self.base,self.delta,self.review,self.cards,'unit-test-only')
        self.assertEqual(self.base,before);self.assertEqual(result['items']['old'],before['items']['old'])
        self.assertEqual(result['items']['auto']['human_status'],'unreviewed')
        self.assertEqual(result['items']['new']['observations'],self.delta['items']['new']['observations'])
        self.assertNotIn('held',result['items'])

    def test_unselected_changed_or_modified_review_blocks(self):
        for change in ('missing','modified','changed','not-human','extra'):
            r=copy.deepcopy(self.review)
            if change=='missing':r['decisions'].pop()
            if change=='modified':r['decisions'][0]['decision']='modify'
            if change=='changed':r['decisions'][0]['observation_sha256']='wrong'
            if change=='not-human':r['source']='automation'
            if change=='extra':r['decisions'].append({**r['decisions'][0],'item_id':'auto'})
            with self.assertRaises(ValueError):promote(self.base,self.delta,r,self.cards,'unit-test-only')


if __name__=='__main__':unittest.main()
