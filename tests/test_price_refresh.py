"""Price updates reject unverified evidence and preserve atomic rollback boundaries."""
import copy
from datetime import date
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import pyarrow.parquet as pq
from common.object_store import StoreUnavailable
from data_pipeline.catalog_io import write_table
from data_pipeline.price_contract import INPUT_SCHEMA,make_plan,digest
from data_pipeline.price_catalog import build,activate,rollback,SANDBOX_MARKER
from data_pipeline.state import write_json
from tools.price_refresh_job import run as job

ROOT=Path(__file__).resolve().parents[1]
BASE='v20261119-2200'
NEXT='v20261124-2301'


class Store:
    def __init__(self,fail=False):self.objects={};self.fail=fail
    def put(self,key,body,content_type):
        if self.fail:raise StoreUnavailable('isolated failure')
        self.objects[key]=body


class PriceRefreshTests(unittest.TestCase):
    def setUp(self):
        (ROOT/'tmp').mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'tmp');self.root=Path(self.temp.name)
        self.data=self.root/'data';self.base=self.data/'index'/BASE;self.base.mkdir(parents=True)
        (self.data/'processed').mkdir();(self.data/SANDBOX_MARKER).write_text('unit fixture')
        (self.data/'index/current').write_text(BASE+'\n')
        self.items=[{'item_id':f'00{i}','name':'fixture pants','product_url':f'https://example.test/products/00{i}',
            'price':10000*i,'list_price':40000,'discount_rate':1-i/4,'price_checked_at':'2026-11-01',
            'category_l1':'pants','category_l2':'카고/워크','fit':'regular','color':'khaki','material':['cotton'],
            'brand':'fixture','gender':'men','curation_status':'approved'} for i in (1,2,3)]
        write_table(self.base/'items.parquet',self.items)
        write_table(self.base/'item_persona_scores.parquet',[{'item_id':r['item_id']} for r in self.items])
        for n in ('assets.snapshot.parquet','collection_source.json','faiss.index','item_neighbors.parquet'):
            (self.base/n).write_bytes(b'unchanged-test-artifact')
        write_json(self.base/'item_ids.json',[r['item_id'] for r in self.items])
        np.save(self.base/'item_embeddings.npy',np.ones((3,768),dtype=np.float32)/np.sqrt(768))
        shutil.copy2(ROOT/'persona/persona_registry.json',self.base/'persona_registry.json')
        write_json(self.base/'manifest.json',{'catalog_version':BASE,'published':True,'mode':'final',
                   'collection_complete':True,'consistency':{'passed':True},'stages':[]})
        for n in ('items.parquet','item_persona_scores.parquet'):shutil.copy2(self.base/n,self.data/'processed'/n)
        (self.root/'evidence.txt').write_text('TEST ONLY: synthetic price observation')
        self.observation={'item_id':'001','status':'verified','price':32000,'list_price':40000,
            'discount_rate':.2,'checked_at':'2026-11-24','source_url':self.items[0]['product_url'],
            'evidence_file':'evidence.txt','evidence_sha256':digest(self.root/'evidence.txt')}
        self.input=self.root/'input.json';self.plan=self.root/'plan.json'
        self.payload={'schema':INPUT_SCHEMA,'base_version':BASE,'test_only':True,'observations':[self.observation]}

    def tearDown(self):self.temp.cleanup()
    def prepare(self):
        write_json(self.input,self.payload)
        plan=make_plan(self.base,self.input,self.items,today=date(2026,11,24));write_json(self.plan,plan)
        return plan
    def candidate(self):
        self.prepare()
        return build(self.data,NEXT,self.plan,self.input)

    def test_plan_and_candidate_do_not_change_current_or_source(self):
        before=digest(self.base/'items.parquet');candidate=self.candidate()
        self.assertEqual((self.data/'index/current').read_text().strip(),BASE)
        self.assertEqual(digest(self.base/'items.parquet'),before)
        self.assertFalse(json.loads((candidate/'manifest.json').read_text(encoding='utf-8'))['published'])
        self.assertEqual(digest(self.base/'faiss.index'),digest(candidate/'faiss.index'))
        self.assertEqual(pq.read_table(candidate/'items.parquet').to_pylist()[0]['price'],32000)

    def test_failure_keeps_last_price_and_date(self):
        self.payload['observations'].append({'item_id':'002','status':'failed','reason':'source_unavailable'})
        candidate=self.candidate();rows=pq.read_table(candidate/'items.parquet').to_pylist()
        self.assertEqual(rows[1],self.items[1])

    def test_bad_or_unverified_observations_rejected(self):
        for field,value in [('price',0),('list_price',31000),('discount_rate',.8),('discount_rate',float('nan')),
                            ('checked_at','2099-01-01'),('checked_at','2020-01-01'),('status','pending'),
                            ('source_url','https://example.test/products/002'),('item_id',1),
                            ('evidence_file','../outside'),('evidence_sha256','0'*64)]:
            with self.subTest(field=field,value=value):
                old=copy.deepcopy(self.payload);self.observation[field]=value
                with self.assertRaises((ValueError,TypeError)):self.prepare()
                self.payload=old;self.observation=self.payload['observations'][0]

    def test_duplicate_ids_rejected(self):
        self.payload['observations']*=2
        with self.assertRaisesRegex(ValueError,'duplicate'):self.prepare()

    def test_checked_date_compares_existing_utc_timestamp_in_kst(self):
        self.items[0]['price_checked_at']='2026-11-23T16:00:00+00:00'
        self.observation['checked_at']='2026-11-23'
        with self.assertRaisesRegex(ValueError,'older_price_check'):self.prepare()
        self.observation['checked_at']='2026-11-24'
        self.assertEqual(self.prepare()['changes'][0]['after']['price_checked_at'],'2026-11-24')

    def test_ambiguous_test_marker_cannot_be_treated_as_real_prices(self):
        for marker in (None,1,'true','false'):
            with self.subTest(marker=marker):
                self.payload['test_only']=marker
                with self.assertRaisesRegex(ValueError,'explicit_boolean'):self.prepare()

    def test_evidence_change_after_plan_blocks_build(self):
        self.prepare();(self.root/'evidence.txt').write_text('changed')
        with self.assertRaisesRegex(ValueError,'hash_mismatch'):build(self.data,NEXT,self.plan,self.input)

    def test_tampered_plan_cannot_override_validated_input(self):
        p=self.prepare();p['changes'][0]['after']['price']=0;write_json(self.plan,p)
        with self.assertRaisesRegex(ValueError,'observations_changed'):build(self.data,NEXT,self.plan,self.input)

    def test_test_input_cannot_use_unmarked_data(self):
        self.prepare();(self.data/SANDBOX_MARKER).unlink()
        with self.assertRaisesRegex(ValueError,'isolated_sandbox'):build(self.data,NEXT,self.plan,self.input)

    def test_source_change_after_plan_blocks_build(self):
        self.prepare();(self.base/'manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'base_changed'):build(self.data,NEXT,self.plan,self.input)

    def test_activate_then_idempotent_replay_and_rollback(self):
        candidate=self.candidate();store=Store();base_bytes=(self.base/'items.parquet').read_bytes()
        self.assertEqual(activate(self.data,NEXT,digest(self.plan),BASE,store)['status'],'activated')
        self.assertEqual((self.data/'processed/items.parquet').read_bytes(),(candidate/'items.parquet').read_bytes())
        self.assertEqual(activate(self.data,NEXT,digest(self.plan),BASE,store)['status'],'already_active')
        self.assertEqual(rollback(self.data,NEXT,store)['status'],'rolled_back')
        self.assertEqual((self.data/'processed/items.parquet').read_bytes(),base_bytes)
        self.assertEqual(rollback(self.data,NEXT,store)['status'],'already_rolled_back')
        self.assertTrue(candidate.exists())

    def test_publication_metadata_failure_preserves_current(self):
        self.candidate();before=(self.data/'processed/items.parquet').read_bytes()
        with self.assertRaises(StoreUnavailable):activate(self.data,NEXT,digest(self.plan),BASE,Store(True))
        self.assertEqual((self.data/'index/current').read_text().strip(),BASE)
        self.assertEqual((self.data/'processed/items.parquet').read_bytes(),before)

    def test_wrong_approval_and_changed_current_rejected(self):
        self.candidate()
        with self.assertRaisesRegex(ValueError,'reviewed_plan'):activate(self.data,NEXT,'wrong',BASE,Store())
        (self.data/'index/current').write_text('v20261123-0000\n')
        with self.assertRaisesRegex(ValueError,'current_changed'):activate(self.data,NEXT,digest(self.plan),BASE,Store())

    def test_corrupted_candidate_rejected(self):
        p=self.candidate();(p/'faiss.index').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'artifact_changed'):activate(self.data,NEXT,digest(self.plan),BASE,Store())

    def test_rollback_metadata_failure_preserves_active(self):
        self.candidate();activate(self.data,NEXT,digest(self.plan),BASE,Store())
        with self.assertRaises(StoreUnavailable):rollback(self.data,NEXT,Store(True))
        self.assertEqual((self.data/'index/current').read_text().strip(),NEXT)

    def test_job_no_input_exits_without_activation(self):
        self.assertEqual(job(self.data,self.root/'missing')['status'],'no_verified_input')
        self.assertEqual((self.data/'index/current').read_text().strip(),BASE)

    def test_job_stale_base_reports_skip_without_new_candidate(self):
        inbox=self.job_input()
        self.payload['base_version']='v20261118-0000'
        write_json(inbox/'input.json',self.payload)
        before=sorted(p.name for p in (self.data/'index').iterdir())
        result=job(self.data,inbox)
        self.assertEqual(result['results'][0]['status'],'stale_base_version')
        self.assertEqual(result['results'][0]['expected_base'],BASE)
        self.assertEqual(before,sorted(p.name for p in (self.data/'index').iterdir()))
        self.assertFalse(result['activated'])

    def test_job_refuses_synthetic_observations(self):
        self.prepare();inbox=self.root/'inbox';inbox.mkdir()
        shutil.copy2(self.input,inbox/'input.json');shutil.copy2(self.root/'evidence.txt',inbox/'evidence.txt')
        with self.assertRaisesRegex(ValueError,'refuses_test'):job(self.data,inbox)

    def job_input(self):
        self.payload['test_only']=False;self.prepare()
        inbox=self.root/'inbox';inbox.mkdir()
        shutil.copy2(self.input,inbox/'input.json');shutil.copy2(self.root/'evidence.txt',inbox/'evidence.txt')
        return inbox

    def test_job_recovers_completed_build_without_a_second_candidate(self):
        from tools.price_refresh import exclusive_json
        inbox=self.job_input()
        def fail_receipt(path,payload):
            if path.name.startswith('job-'):raise OSError('simulated interruption after build')
            exclusive_json(path,payload)
        with patch('tools.price_refresh_job.exclusive_json',side_effect=fail_receipt):
            with self.assertRaises(OSError):job(self.data,inbox)
        before=sorted(p.name for p in (self.data/'index').iterdir())
        with patch('tools.price_refresh_job.build',side_effect=AssertionError('must reuse completed build')):
            result=job(self.data,inbox)
        self.assertEqual(result['results'][0]['status'],'candidate_ready_for_review')
        self.assertEqual(before,sorted(p.name for p in (self.data/'index').iterdir()))
        self.assertEqual(job(self.data,inbox)['results'][0]['status'],'already_processed')
        self.assertEqual((self.data/'index/current').read_text().strip(),BASE)

    def test_job_preserves_a_minute_version_collision_and_defers(self):
        inbox=self.job_input();self.payload['observations'][0]['price']=30000
        self.payload['observations'][0]['discount_rate']=.25
        write_json(inbox/'second.json',self.payload)
        from tools.price_refresh_job import datetime,SEOUL
        with patch('tools.price_refresh_job.datetime') as clock:
            clock.now.return_value=datetime.now(SEOUL)
            result=job(self.data,inbox)
        self.assertEqual([r['status'] for r in result['results']],['candidate_ready_for_review','version_slot_busy_retry_next_run'])
        self.assertEqual((self.data/'index/current').read_text().strip(),BASE)


if __name__=='__main__':unittest.main()
