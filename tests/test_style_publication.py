import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from common.style_policy import StyleStore,policy,calculate
from common.style_artifact import digest, REVIEW_SCOPE, RELEASE_SCOPE
from tools.style_integration.observation import features


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'labels.json'
        obs={k:'unobservable' for k in features()};obs.update(plain_surface='present',regular_outline='present')
        self.artifact={'catalog_version':'v','policy_version':policy()['version'],'label_version':'labels1','scope':RELEASE_SCOPE,
            'publication_policy':{'approved':True,'approval_id':'unit-test-approval'},'items':{'a':{'item_id':'a',**calculate(obs),
            'publication':'accepted_auto','automatic_validation':'passed','observations':obs}}}
        self.catalog=SimpleNamespace(version='v',items={'a':{'item_id':'a'}},manifest={'unit':'test'})
        binding={'item_id':'a','catalog_version':'v','policy_sha256':digest(policy()),
            'image_sha256':'a'*64,'original_image_sha256':'b'*64,'prompt_sha256':'c'*64}
        raw=json.dumps({'status':'ok','value':obs,'binding':binding})
        raw_sha=hashlib.sha256(raw.encode()).hexdigest()
        self.artifact.update(policy_sha256=digest(policy()),catalog_manifest_sha256=digest(self.catalog.manifest),source_records={raw_sha:raw})
        self.artifact['items']['a'].update(raw_sha256=raw_sha,binding=binding)
        self.env={}
    def load(self):
        self.path.write_text(json.dumps(self.artifact),encoding='utf8')
        with patch.dict('os.environ',{'STYLE_LABEL_PATH':str(self.path),'STYLE_LABEL_SHA256':hashlib.sha256(self.path.read_bytes()).hexdigest(),'STYLE_LABEL_VERSION':'labels1',**self.env}):return StyleStore(self.catalog)
    def test_fixture_flag_alone_cannot_enable_in_production(self):
        self.artifact['scope']='test_fixture_not_ai_quality';self.env={'STYLE_ALLOW_FIXTURE':'1','STYLE_RUNTIME':'production'}
        with self.assertRaisesRegex(ValueError,'fixture_forbidden'):self.load()
    def test_empty_unapproved_artifact_rejected(self):
        self.artifact['items']={};self.artifact['publication_policy']['approved']=False
        with self.assertRaises(ValueError):self.load()
    def test_expected_hash_not_just_self_reported(self):
        self.env={'STYLE_LABEL_SHA256':'wrong'}
        with self.assertRaisesRegex(ValueError,'digest_or_version'):self.load()
    def test_policy_content_and_catalog_content_are_bound(self):
        for field in ('policy_sha256','catalog_manifest_sha256'):
            old=self.artifact[field];self.artifact[field]='wrong'
            with self.assertRaises(ValueError):self.load()
            self.artifact[field]=old
    def test_review_is_explicitly_isolated_and_not_published(self):
        self.artifact['scope']=REVIEW_SCOPE;self.artifact['publication_policy']['approved']=False
        self.artifact['items']['a']['publication']='review_candidate'
        with self.assertRaises(ValueError):self.load()
        self.env={'STYLE_RUNTIME':'isolated','STYLE_ALLOW_REVIEW':'1'}
        self.assertFalse(self.load().artifact['publication_approved'])
        self.env['STYLE_RUNTIME']='production'
        with self.assertRaises(ValueError):self.load()
    def test_forged_human_status_rejected(self):
        self.artifact['items']['a']['human_status']='reviewed'
        with self.assertRaisesRegex(ValueError,'cannot_claim_human'):self.load()
    def test_raw_provenance_and_observation_cannot_drift(self):
        key=next(iter(self.artifact['source_records']));self.artifact['source_records'][key]+=' '
        with self.assertRaisesRegex(ValueError,'source_hash'):self.load()
    def test_test_only_and_held_flags_rejected(self):
        self.artifact['test_only']=True
        with self.assertRaises(ValueError):self.load()
        self.artifact['test_only']=False;self.artifact['items']['a']['hold_reasons']=['target contamination']
        with self.assertRaises(ValueError):self.load()
    def test_held_cannot_be_published(self):
        self.artifact['items']['a']['publication']='hold'
        with self.assertRaises(ValueError):self.load()
    def test_held_id_cannot_also_be_published_or_unknown(self):
        for key in ('a','unknown'):
            self.artifact['held']={key:{'reason':'hold'}}
            with self.assertRaisesRegex(ValueError,'held_item_identity_or_publication_conflict'):self.load()
    def test_auto_does_not_claim_human(self):
        self.assertEqual(self.load().evidence('a',['minimal'])['human_status'],'unreviewed')
    def test_auto_requires_confirmed_policy(self):
        self.artifact['publication_policy']['approved']=False
        with self.assertRaises(ValueError):self.load()
    def test_unknown_not_positive(self):
        self.artifact['items']['a']['state']='undeterminable'
        with self.assertRaises(ValueError):self.load()
    def test_human_requires_a_review_reference(self):
        self.artifact['items']['a']['publication']='accepted_human'
        with self.assertRaises(ValueError):self.load()
    def test_changed_bytes_change_cache_version(self):
        before=self.load().label_version;self.artifact['items']['a']['note']='new evidence'
        self.assertNotEqual(before,self.load().label_version)
    def test_no_person_can_be_inferred_from_automation(self):
        from tools.style_integration.review_data import save_reviews
        with self.assertRaises(ValueError):save_reviews({'reviewer':'qa','session_id':'s','decisions':[]},qa=True)
    def test_fabricated_grade_is_rejected(self):
        self.artifact['items']['a']['styles']['minimal']['degree']=3
        with self.assertRaises(ValueError):self.load()
    def test_duplicate_raw_json_rejected_without_last_value_winning(self):
        from tools.style_integration.common.ai_gateway import unique_object
        with self.assertRaises(ValueError):json.loads('{"feature":"present","feature":"absent"}',object_pairs_hook=unique_object)

if __name__=='__main__':unittest.main()
