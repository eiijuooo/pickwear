import copy
import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path
from common.style_artifact import digest
from tests.test_catalog_label_resume import observation
from tools.catalog_final.checkpoint import Ledger,StopRun
from tools.catalog_followup.input_revision import revise
from tools.catalog_followup.revision_ledger import RevisionLedger
from tools.catalog_followup import observation_revision as contract
from tools.catalog_final import resume_contract


class InputRevisionTests(unittest.TestCase):
    def sample(self):
        binding={'item_id':'001'}
        return {'item_id':'001','binding':binding,'job_sha256':digest(binding),
            'image':{'path':'one.jpg','sha256':'a'*64},'target_hint':{'category_l1':'pants'}}

    def ledger(self,folder,jobs):
        plan={'history':{},'limits':{'max_count_token_requests':1,'max_generation_attempts':1,'max_usd':.1}}
        ledger=Ledger(Path(folder)/'ledger.sqlite3',plan,digest(plan));ledger.initialize(jobs);return ledger

    def test_revised_input_uses_same_budget_row_and_cannot_repeat(self):
        old=self.sample();new=revise(old)
        with tempfile.TemporaryDirectory() as d:
            base=self.ledger(d,[old]);proxy=RevisionLedger(base,[old],[new]);key=new['job_sha256']
            self.assertTrue(proxy.claim(key));proxy.reserve_count(key);proxy.counted(key,100)
            proxy.reserve_generation(key,.02);proxy.finish_generation(key,'ok',.01)
            self.assertFalse(proxy.claim(key));self.assertEqual(base.stats()['jobs'],1)
            self.assertEqual(base.stats()['generation_attempts'],1)
            self.assertAlmostEqual(base.stats()['known_actual_usd'],.01)

    def test_already_attempted_original_is_never_recalled(self):
        old=self.sample();new=revise(old)
        with tempfile.TemporaryDirectory() as d:
            base=self.ledger(d,[old]);key=old['job_sha256'];base.claim(key);base.reserve_count(key)
            base.reserve_generation(key,.02);base.finish_generation(key,'provider_failure',None)
            self.assertFalse(RevisionLedger(base,[old],[new]).claim(new['job_sha256']))
            self.assertEqual(base.stats()['unknown_or_inflight_reserved_usd'],.02)

    def test_changed_identity_and_image_rejected(self):
        old=self.sample();new=revise(old)
        with tempfile.TemporaryDirectory() as d:
            base=self.ledger(d,[old]);new['item_id']='002'
            with self.assertRaises(StopRun):RevisionLedger(base,[old],[new])
            new=revise(old);new['image']['sha256']='b'*64
            with self.assertRaises(StopRun):RevisionLedger(base,[old],[new])

    def test_cost_reservation_limit_not_reset(self):
        old=self.sample();new=revise(old)
        with tempfile.TemporaryDirectory() as d:
            base=self.ledger(d,[old]);proxy=RevisionLedger(base,[old],[new]);key=new['job_sha256']
            proxy.claim(key);proxy.reserve_count(key)
            with self.assertRaisesRegex(StopRun,'cost_cap'):proxy.reserve_generation(key,.11)
            self.assertEqual(base.stats()['generation_attempts'],0)

    def test_contract_keeps_unknown_and_quarantine_without_repair(self):
        for change in ({'view':'partial'},{'view':'detail'},{'status':'ambiguous'}):
            value=observation();value['target'].update(kind='pants',**change);original=copy.deepcopy(value)
            a=contract.validate(value,{}, {},{'category_l1':'pants'})
            b=resume_contract.validate(value,{}, {},{'category_l1':'pants'})
            self.assertEqual(a['publication'],'hold');self.assertEqual(a['issues'],b['issues'])
            self.assertEqual(value,original)
        value=observation();value['target']['kind']='pants';value['features']['concealed_closure']='present'
        self.assertEqual(contract.validate(value,{}, {},{'category_l1':'pants'})['publication'],'hold')

    def test_count_only_resume_uses_identical_receipt_and_no_second_count(self):
        from tools.catalog_followup.observe_revision_resume import CountedRevisionLedger
        old=self.sample();new=revise(old);key=new['job_sha256']
        with tempfile.TemporaryDirectory() as d:
            base=self.ledger(d,[old]);proxy=RevisionLedger(base,[old],[new])
            proxy.claim(key);proxy.reserve_count(key);proxy.counted(key,123)
            folder=Path(d)/'token-receipts';folder.mkdir()
            row={'http_status':200,'binding':new['binding'],'job_sha256':key,'item_id':'001',
                 'response_body':json.dumps({'totalTokens':123})}
            (folder/(key+'.json')).write_text(json.dumps(row))
            with patch('tools.catalog_followup.observe_revision_resume.PRIOR',Path(d)):
                resumed=CountedRevisionLedger(base,[old],[new])
                self.assertTrue(resumed.claim(key));self.assertEqual(resumed.prior_count(key),123)
                resumed.reserve_generation(key,.02);resumed.finish_generation(key,'ok',.01)
                self.assertEqual(base.stats()['count_requests'],1)
                self.assertFalse(resumed.claim(key))
                row['binding']={};(folder/(key+'.json')).write_text(json.dumps(row))
                with self.assertRaisesRegex(StopRun,'not_same_request'):CountedRevisionLedger(base,[old],[new])


if __name__=='__main__':unittest.main()
