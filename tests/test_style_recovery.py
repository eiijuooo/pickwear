import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from common import style_target_observation as contract
from common import style_garment_contract as grouped
from common import style_evidence_contract as local_evidence
from common import style_feature_notes as linked
from common.style_artifact import digest
from tools.catalog_followup.recovery_ledger import RecoveryLedger
from tools.catalog_final.checkpoint import Ledger,StopRun


class RecoveryTests(unittest.TestCase):
    def value(self):
        return {'target':{'status':'identified','kind':'pants','view':'whole',
            'outline_visible':True,'surface_visible':True,'closure_visible':False,
            'description':'하의의 허리부터 바짓단까지 정면이 보임'},
            'features':{k:'unobservable' for k in contract.base.features()},'evidence':[]}

    def test_partial_contract_does_not_force_previous_partial(self):
        s=contract.schema()
        self.assertIn('whole',s['properties']['target']['properties']['view']['enum'])
        self.assertNotIn('enum',s['properties']['target']['properties']['outline_visible'])
        self.assertNotIn('maxItems',s['properties']['evidence'])

    def test_hidden_waist_cannot_claim_whole(self):
        v=self.value();v['target']['description']='상의로 허리가 가려진 바지'
        result=contract.validate(v,{}, {}, {'category_l1':'pants'})
        self.assertIn('whole_pants_with_explicitly_occluded_waist',result['content_holds'])
        self.assertEqual(result['publication'],'hold')

    def test_original_is_not_rewritten_and_contradiction_stays_hold(self):
        v=self.value();v['features'].update(plain_surface='present',large_graphic='present')
        v['evidence']=[{'feature':k,'detail':'시험용 근거'} for k in ('plain_surface','large_graphic')]
        before=copy.deepcopy(v);r=contract.validate(v,{}, {}, {'category_l1':'pants'})
        self.assertEqual(v,before);self.assertEqual(r['publication'],'hold')
        self.assertIn('contradiction:plain_surface:large_graphic',r['issues'])

    def test_grouped_partial_keeps_local_evidence_without_fabricating_global(self):
        old=self.value();old['target'].update(view='partial',outline_visible=False)
        v={'target':old['target'],'whole_garment':None,
            'local_features':{k:w for k,w in old['features'].items() if k not in grouped.GLOBAL_FEATURES},'evidence':[]}
        v['local_features']['cargo_pockets']='present'
        v['evidence']=[{'feature':'cargo_pockets','detail':'허벅지 옆 덮개 포켓'}]
        before=copy.deepcopy(v);p=grouped.projection(v)
        self.assertEqual(p['features']['cargo_pockets'],'present')
        self.assertEqual(p['features']['plain_surface'],'unobservable');self.assertEqual(v,before)
        result=grouped.validate(v,{}, {}, {'category_l1':'pants'})
        self.assertTrue(result['schema_pass'])
        self.assertNotIn('partial_plain_surface_overclaim',result['issues'])
        v['whole_garment']={k:'unobservable' for k in grouped.GLOBAL_FEATURES}
        self.assertIn('partial_global_group_overclaim',grouped.validate(v,{}, {}, {'category_l1':'pants'})['content_holds'])

    def test_ledger_keeps_old_attempts_reservations_and_forbids_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.sqlite3'
            plan={'limits':{},'history':{'old':True}}
            old=Ledger(path,plan,digest(plan))
            with old.db(True) as db:
                db.execute('CREATE TABLE scope_amendments(version TEXT PRIMARY KEY,sha256 TEXT,body TEXT)')
                db.execute("INSERT INTO jobs(key,item_id,status,attempts,reservation,actual) VALUES('old','old','finished',1249,0,1.81709)")
                db.execute("INSERT INTO jobs(key,item_id,status,attempts,reservation) VALUES('unknown','unknown','failed',0,0.10665675)")
            a={'version':'test','approved':True,'prior_known_usd':1.81709,'prior_unknown_reserved_usd':0.10665675,
                'limits':{'max_generation_attempts':2210,'max_count_token_requests':2213,'max_usd':6}}
            jobs=[{'item_id':'new','job_sha256':'new-key'}]
            ledger=RecoveryLedger(path,plan,a,jobs)
            self.assertTrue(ledger.claim('new-key'));self.assertFalse(ledger.claim('new-key'))
            ledger.reserve_count('new-key');ledger.counted('new-key',100)
            with self.assertRaises(StopRun):ledger.reserve_generation('new-key',5)
            ledger.reserve_generation('new-key',0.02)
            with self.assertRaises(StopRun):ledger.reserve_generation('new-key',0.02)
            self.assertAlmostEqual(ledger.stats()['cost_guard_usd'],1.81709+.10665675+.02)
            resumed=RecoveryLedger(path,plan,a,jobs)
            self.assertEqual(resumed.stats()['generation_attempts'],1250)
            with self.assertRaises(StopRun):resumed.claim('outside')
            with self.assertRaises(StopRun):RecoveryLedger(path,plan,a,[{'item_id':'new','job_sha256':'duplicate-key'}])

    def test_local_contract_does_not_create_absence_or_repair_raw(self):
        v=self.value();v['target'].pop('outline_visible');v['target']['view']='partial'
        value={'target':v['target'],'whole_garment':None,'local_features':{k:w for k,w in v['features'].items()
            if k not in grouped.GLOBAL_FEATURES},'evidence':[]}
        before=copy.deepcopy(value);p=local_evidence.projection(value)
        self.assertFalse(p['target']['outline_visible']);self.assertEqual(value,before)
        value['local_features']['large_graphic']='absent'
        with self.assertRaises(ValueError):local_evidence.projection(value)

    def test_linked_evidence_has_no_independent_claim_to_lose(self):
        t=self.value()['target'];t.pop('outline_visible');t['view']='partial'
        v={'target':t,'whole_garment':None,'local_features':{k:None for k in contract.base.features() if k not in grouped.GLOBAL_FEATURES}}
        v['local_features']['cargo_pockets']='허벅지 덮개 포켓'
        old=copy.deepcopy(v);result=linked.projection(v)
        self.assertEqual(v,old)
        self.assertEqual(result['evidence'],[{'feature':'cargo_pockets','detail':'허벅지 덮개 포켓'}])
        self.assertEqual(result['features']['cargo_pockets'],'present')
        self.assertEqual(result['features']['plain_surface'],'unobservable')


if __name__=='__main__':unittest.main()
