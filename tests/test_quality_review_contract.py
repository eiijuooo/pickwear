import copy
import unittest
from common.style_artifact import digest
from tools.railway_quality.review_contract import validate,REVIEW_VERSION,BINDINGS
from tools.railway_quality.release import promote


class ReviewContractTests(unittest.TestCase):
    def setUp(self):
        self.data={'cards':[{'card_id':'product:held','item_id':'held','kind':'product','held':True,
            **{k:k for k in BINDINGS}}, {'card_id':'outfit:case','item_id':None,'kind':'outfit',
            **{k:k+'outfit' for k in BINDINGS}}]}
        self.review={'source':'human_explicit_choices','reviewer':'synthetic unit fixture, not human',
            'review_version':REVIEW_VERSION,'data_sha256':digest(self.data),'submission_kind':'final',
            'decisions':[{**{k:v for k,v in c.items() if k in ('card_id','item_id',*BINDINGS)},
                          'decision':'okay' if c['kind']=='product' else 'swap'} for c in self.data['cards']]}

    def test_partial_zero_and_duplicate_not_final(self):
        for mutate in (lambda r:r.update(decisions=[]),lambda r:r.update(submission_kind='draft'),
                       lambda r:r['decisions'].pop(),lambda r:r['decisions'].append(r['decisions'][0])):
            r=copy.deepcopy(self.review);mutate(r)
            with self.assertRaises(ValueError):validate(r,self.data)

    def test_each_evidence_binding_and_ids_checked(self):
        for field in ('item_id',*BINDINGS):
            r=copy.deepcopy(self.review);r['decisions'][0][field]='tampered'
            with self.assertRaisesRegex(ValueError,'evidence_changed'):validate(r,self.data)
        altered=copy.deepcopy(self.data);altered['cards'][0]['held']=False
        with self.assertRaisesRegex(ValueError,'identity_or_version'):validate(self.review,altered)

    def test_human_okay_does_not_promote_automatic_hold(self):
        result=validate(self.review,self.data)
        self.assertEqual(result['automatic_held_ids'],['held']);self.assertFalse(result['publication_approved'])
        base={'items':{'old':{'untouched':True}},'source_records':{}}
        delta={'items':{},'held':{'held':{'reason':'source_conflict'}},'source_records':{}}
        card=self.data['cards'][0];review={**self.review,'decisions':self.review['decisions'][:1]}
        out=promote(base,delta,review,[card],'synthetic unit test, not deployment approval')
        self.assertEqual(out['items'],base['items']);self.assertIn('held',out['held'])
        delta['items']['held']={}
        with self.assertRaisesRegex(ValueError,'held_candidate'):promote(base,delta,review,[card],'test')


if __name__=='__main__':unittest.main()
