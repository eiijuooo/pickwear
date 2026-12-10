import copy
import json
import unittest
from pathlib import Path
from common.style_artifact import digest
from common.style_expanded_source import verify, feature_source
from common.style_policy import policy
from tools.catalog_followup import observation_scoped
from tools.catalog_followup.expanded_source import wrap

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/'output/catalog-maintenance-20261209-r4'


class ExpandedSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original = {j['item_id']:j for j in map(json.loads,(RUN/'expansion-queue.jsonl').read_text().splitlines())}
        for job in map(json.loads,(RUN/'scoped-revision/queue.jsonl').read_text().splitlines()):
            vp = RUN/'observation-scoped/validation'/(job['job_sha256']+'.json')
            if not vp.exists():continue
            val = json.loads(vp.read_text())
            if val.get('publication') != 'auto_candidate_pending_policy' or not job['binding']['local_only']:continue
            rp = RUN/'observation-scoped/receipts'/(job['job_sha256']+'.json')
            cls.label,text = wrap(rp,vp,job,original[job['item_id']],json.loads((RUN/'scope-amendment.json').read_text()))
            cls.record=json.loads(text);cls.hint=job['target_hint'];break
        else:raise RuntimeError('no_observed_partial_candidate_for_replay_test')

    def test_original_partial_evidence_admitted(self):
        verify(self.record,digest(policy()))
        self.assertEqual(feature_source(self.record,self.label,self.hint),self.record['value']['features'])

    def test_raw_feature_edit_rejected(self):
        x=copy.deepcopy(self.record);x['value']['features']['plain_surface']='present'
        with self.assertRaises(ValueError):verify(x,digest(policy()))

    def test_changed_catalog_target_rejected(self):
        with self.assertRaises(ValueError):feature_source(self.record,self.label,dict(self.hint,category_l1='other'))

    def test_scope_change_rejected(self):
        x=copy.deepcopy(self.record);x['provenance']['scope_amendment']['limits']['max_usd']=7
        x['provenance']['scope_amendment_sha256']=digest(x['provenance']['scope_amendment'])
        with self.assertRaises(ValueError):verify(x,digest(policy()))

    def test_hold_cannot_be_admitted(self):
        x=copy.deepcopy(self.record);x['value']['target']['status']='ambiguous'
        with self.assertRaises(ValueError):feature_source(x,self.label,self.hint)

    def test_scope_grammar_is_not_a_whole_garment_observation(self):
        schema=observation_scoped.schema(True)
        self.assertEqual(schema['properties']['target']['properties']['outline_visible']['enum'],[False])
        self.assertEqual(schema['properties']['features']['properties']['plain_surface']['enum'],['unobservable'])
        self.assertNotIn('maxItems',schema['properties']['evidence'])


if __name__=='__main__':unittest.main()
