import tempfile
from pathlib import Path
import unittest
from common.style_artifact import digest
from tools.catalog_final.checkpoint import Ledger,StopRun
from tools.catalog_followup.expanded_ledger import ExpandedLedger


class ExpandedLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'ledger.db'
        self.plan={'history':{},'limits':{'max_count_token_requests':413,'max_generation_attempts':413,'max_usd':6}}
        self.old=Ledger(self.path,self.plan,digest(self.plan))
        self.old.initialize([{'job_sha256':'old','item_id':'prior'}])
        with self.old.db(True) as db:
            db.execute("UPDATE jobs SET attempts=1,actual=.4,status='content_hold' WHERE key='old'")
        self.amendment={'approved':True,'version':'test','prior_generation_attempts':1,'prior_known_usd':.4,
            'limits':{'max_additional_generation_attempts':1167,'max_generation_attempts':1449,'max_usd':6,'max_count_token_requests':1451}}
        self.jobs=[{'job_sha256':'new','item_id':'prior','request_kind':'reobservation'}]

    def tearDown(self):self.tmp.cleanup()

    def test_reobservation_preserves_previous_attempt_and_no_duplicate(self):
        ledger=ExpandedLedger(self.path,self.plan,self.amendment,self.jobs)
        self.assertTrue(ledger.claim('new'));ledger.reserve_count('new');ledger.counted('new',2000)
        ledger.reserve_generation('new',.02)
        self.assertEqual(ledger.stats()['generation_attempts'],2)
        self.assertFalse(ledger.claim('new'))
        again=ExpandedLedger(self.path,self.plan,self.amendment,self.jobs)
        self.assertEqual(again.stats()['generation_attempts'],2)
        with ledger.db() as db:self.assertEqual(db.execute("SELECT attempts,actual,status FROM jobs WHERE key='old'").fetchone(),(1,.4,'content_hold'))

    def test_inflight_and_prior_cost_share_single_cap(self):
        ledger=ExpandedLedger(self.path,self.plan,self.amendment,self.jobs)
        ledger.claim('new');ledger.reserve_count('new');ledger.counted('new',2000)
        with self.assertRaises(StopRun):ledger.reserve_generation('new',5.61)
        self.assertEqual(ledger.stats()['generation_attempts'],1)

    def test_changed_scope_or_old_unattempted_job_cannot_be_claimed(self):
        ledger=ExpandedLedger(self.path,self.plan,self.amendment,self.jobs)
        with self.assertRaises(StopRun):ledger.claim('old')
        with self.assertRaises(StopRun):
            ExpandedLedger(self.path,self.plan,self.amendment,[dict(self.jobs[0],job_sha256='different')])


if __name__=='__main__':unittest.main()
