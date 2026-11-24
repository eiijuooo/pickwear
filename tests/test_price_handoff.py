"""Independent service roots: seal, CAS pointer, and cron base follow-up."""
import json
import shutil
import unittest
from unittest.mock import patch

from tests import test_price_refresh as fixtures
from tests.test_price_refresh import Store,BASE,NEXT
from data_pipeline.price_catalog import activate
from data_pipeline.price_contract import digest
from data_pipeline.state import write_json
from tools.price_catalog_handoff import stage,sync_job_base
from tools.price_refresh_job import run


class HandoffTests(unittest.TestCase):
    setUp=fixtures.PriceRefreshTests.setUp
    tearDown=fixtures.PriceRefreshTests.tearDown
    prepare=fixtures.PriceRefreshTests.prepare
    candidate=fixtures.PriceRefreshTests.candidate
    job_input=fixtures.PriceRefreshTests.job_input

    def ready(self):
        self.payload['test_only']=False
        self.candidate()
        target=self.root/'role-state'
        shutil.copytree(self.data,target,ignore=shutil.ignore_patterns(NEXT))
        return target

    def test_stage_three_roots_and_idempotent_replay_preserve_current(self):
        target=self.ready();roots=[target]
        for name in ('search','gateway'):
            other=self.root/name;shutil.copytree(target,other);roots.append(other)
        hashes=[]
        for other in roots:
            before=digest(other/'processed/items.parquet')
            result=stage(self.data,other,NEXT,digest(self.plan),BASE)
            hashes.append(result['files'])
            self.assertEqual((other/'index/current').read_text().strip(),BASE)
            self.assertEqual(digest(other/'processed/items.parquet'),before)
            self.assertEqual(stage(self.data,other,NEXT,digest(self.plan),BASE)['status'],'already_staged')
        self.assertEqual(hashes[0],hashes[1]);self.assertEqual(hashes[1],hashes[2])

    def test_staging_refuses_changed_base_pointer_or_candidate(self):
        target=self.ready()
        with self.assertRaisesRegex(ValueError,'current_changed'):
            stage(self.data,target,NEXT,digest(self.plan),'v20261118-0000')
        (target/'index'/BASE/'items.parquet').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'base_changed'):
            stage(self.data,target,NEXT,digest(self.plan),BASE)

    def test_staging_refuses_test_price_and_existing_conflicting_folder(self):
        target=self.ready();(target/'index'/NEXT).mkdir()
        with self.assertRaisesRegex(ValueError,'version_conflict'):
            stage(self.data,target,NEXT,digest(self.plan),BASE)
        self.assertTrue((target/'index'/NEXT).exists())

    def test_partial_copy_is_preserved_and_retry_does_not_activate(self):
        target=self.ready()
        def fail_copy(source,destination):
            destination.mkdir();(destination/'partial').write_text('incomplete');raise OSError('interrupted')
        with patch('tools.price_catalog_handoff.shutil.copytree',side_effect=fail_copy):
            with self.assertRaises(OSError):stage(self.data,target,NEXT,digest(self.plan),BASE)
        self.assertFalse((target/'index'/NEXT).exists())
        self.assertEqual(len(list((target/'index').glob('.staging-*'))),1)
        self.assertEqual(stage(self.data,target,NEXT,digest(self.plan),BASE)['status'],'staged')

    def test_sync_requires_published_source_and_exact_manifest(self):
        target=self.ready();source=self.data/'index'/NEXT
        with self.assertRaisesRegex(ValueError,'source_not_current_published'):
            sync_job_base(self.data,target,NEXT,digest(source/'manifest.json'),BASE)
        activate(self.data,NEXT,digest(self.plan),BASE,Store())
        with self.assertRaisesRegex(ValueError,'source_manifest_mismatch'):
            sync_job_base(self.data,target,NEXT,'wrong',BASE)
        self.assertEqual((target/'index/current').read_text().strip(),BASE)

    def test_sync_reuses_completed_candidate_and_stale_inputs_skip(self):
        target=self.ready()
        stage(self.data,target,NEXT,digest(self.plan),BASE)
        activate(self.data,NEXT,digest(self.plan),BASE,Store())
        h=digest(self.data/'index'/NEXT/'manifest.json')
        result=sync_job_base(self.data,target,NEXT,h,BASE)
        self.assertEqual(result['version'],NEXT)
        self.assertEqual(digest(target/'processed/items.parquet'),digest(self.data/'processed/items.parquet'))
        self.assertEqual(sync_job_base(self.data,target,NEXT,h,BASE)['version'],NEXT)
        inbox=self.job_input()
        self.assertEqual(run(target,inbox)['results'][0]['status'],'stale_base_version')
        source=json.loads((inbox/'input.json').read_text());source['base_version']=NEXT
        write_json(inbox/'input.json',source)
        self.assertEqual(run(target,inbox)['results'][0]['status'],'no_change')
        self.assertEqual(run(target,inbox)['results'][0]['status'],'already_processed')

    def test_sync_write_failure_preserves_old_pointer_and_processed(self):
        target=self.ready();activate(self.data,NEXT,digest(self.plan),BASE,Store())
        from tools.price_catalog_handoff import atomic_write
        def fail_current(path,writer):
            if path.name=='current':raise OSError('interruption')
            atomic_write(path,writer)
        before=digest(target/'processed/items.parquet')
        with patch('tools.price_catalog_handoff.atomic_write',side_effect=fail_current):
            with self.assertRaises(OSError):
                sync_job_base(self.data,target,NEXT,digest(self.data/'index'/NEXT/'manifest.json'),BASE)
        self.assertEqual((target/'index/current').read_text().strip(),BASE)
        self.assertEqual(digest(target/'processed/items.parquet'),before)


if __name__=='__main__':unittest.main()
