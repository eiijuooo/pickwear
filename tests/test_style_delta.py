import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from common.style_policy import StyleStore,policy,calculate
from common.style_artifact import digest,RELEASE_SCOPE,REVIEW_SCOPE
from tools.style_integration.observation import features


class DeltaTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.cat=SimpleNamespace(version='v',manifest={},items={'a':{},'b':{}})
        self.base=self.doc('a',False);self.delta=self.doc('b',True)

    def doc(self,key,review):
        obs={k:'unobservable' for k in features()};obs.update(plain_surface='present',regular_outline='present')
        binding={'item_id':key,'catalog_version':'v','policy_sha256':digest(policy()),'image_sha256':'a'*64,'original_image_sha256':'b'*64,'prompt_sha256':'c'*64}
        raw=json.dumps({'status':'ok','value':obs,'binding':binding});sha=hashlib.sha256(raw.encode()).hexdigest()
        return {'catalog_version':'v','catalog_manifest_sha256':digest({}),'policy_version':policy()['version'],
            'policy_sha256':digest(policy()),'label_version':key,'scope':REVIEW_SCOPE if review else RELEASE_SCOPE,
            'publication_policy':{'approved':not review,'approval_id':None if review else 'existing-test'},
            'items':{key:{'item_id':key,**calculate(obs),'observations':obs,'binding':binding,'raw_sha256':sha,
                'automatic_validation':'passed','publication':'review_candidate' if review else 'accepted_auto'}},'source_records':{sha:raw}}

    def run_load(self, runtime='isolated',wrong_base=False):
        base=self.root/'base.json';base.write_text(json.dumps(self.base),encoding='utf8');base_sha=hashlib.sha256(base.read_bytes()).hexdigest()
        self.delta['base_release_sha256']='wrong' if wrong_base else base_sha
        delta=self.root/'delta.json';delta.write_text(json.dumps(self.delta),encoding='utf8')
        with patch.dict(os.environ,{'STYLE_RUNTIME':runtime,'STYLE_ALLOW_REVIEW':'1','STYLE_LABEL_PATH':str(base),
             'STYLE_LABEL_SHA256':base_sha,'STYLE_LABEL_VERSION':'a','STYLE_LABEL_DELTA_PATH':str(delta),
             'STYLE_LABEL_DELTA_SHA256':hashlib.sha256(delta.read_bytes()).hexdigest(),'STYLE_LABEL_DELTA_VERSION':'b'}):return StyleStore(self.cat)

    def test_existing_labels_and_review_state_are_preserved(self):
        old=copy.deepcopy(self.base['items']['a']);store=self.run_load()
        self.assertEqual(store.labels['a'],old);self.assertEqual(store.labels['b']['human_status'],'unreviewed')
        self.assertFalse(store.artifact['publication_approved']);self.assertEqual(len(store.labels),2)

    def test_unpublished_rebase_is_isolated_and_new_label_leaves_held(self):
        self.base['scope']='catalog_rebase_candidate'
        self.base['publication_policy']={'approved':False}
        self.base['held']={'b':{'reason':'previously_unobserved'}}
        store=self.run_load()
        self.assertNotIn('b',store.artifact['held_item_ids'])
        self.assertFalse(store.artifact['publication_approved'])
        with self.assertRaisesRegex(ValueError,'unpublished'):self.run_load('production')

    def test_live_or_wrong_base_rejected(self):
        with self.assertRaisesRegex(ValueError,'isolated'):self.run_load('production')
        with self.assertRaisesRegex(ValueError,'base_mismatch'):self.run_load(wrong_base=True)

    def test_cannot_replace_existing_or_claim_human(self):
        self.delta=self.doc('a',True);self.delta['label_version']='b'
        with self.assertRaisesRegex(ValueError,'replace'):self.run_load()
        self.delta=self.doc('b',True);self.delta['items']['b']['human_status']='reviewed'
        with self.assertRaisesRegex(ValueError,'cannot_claim_human'):self.run_load()


if __name__=='__main__':unittest.main()
