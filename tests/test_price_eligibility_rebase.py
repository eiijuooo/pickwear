"""Price derivatives must retain current admission, blocked IDs and label evidence."""
import copy
import json
from types import SimpleNamespace
import unittest
from pathlib import Path

from common.catalog_admission import load as admission_load, row_hash
from common.catalog_eligibility import POLICY_VERSION
from data_pipeline.catalog_io import write_table
from data_pipeline.price_catalog import build
from data_pipeline.price_contract import digest
from data_pipeline.state import write_json
from tests import test_price_refresh as fixtures


class PriceEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.fx=fixtures.PriceRefreshTests()
        self.fx.setUp()
        for row in self.fx.items:
            row.update(has_image=True,slot='bottom',source_image_url='https://example.test/'+row['item_id']+'.jpg')
        write_table(self.fx.base/'items.parquet',self.fx.items)
        self.admission={'policy_version':POLICY_VERSION,'catalog_version':fixtures.BASE,
            'source_catalog':fixtures.BASE,'source_manifest_sha256':'a'*64,'original_count':4,
            'decision_sha256':'b'*64,
            'eligible':{r['item_id']:{'source_row_sha256':row_hash(r),'current_row_sha256':row_hash(r)}
                        for r in self.fx.items},
            'blocked':{'999':{'item_id':'999','status':'excluded','reason':'underwear'}},
            'inherited_labels':{}}
        write_json(self.fx.base/'eligibility.json',self.admission)
        manifest=json.loads((self.fx.base/'manifest.json').read_text())
        manifest['eligibility']={'policy_version':POLICY_VERSION,'sha256':digest(self.fx.base/'eligibility.json')}
        write_json(self.fx.base/'manifest.json',manifest)

    def tearDown(self):
        self.fx.tearDown()

    def test_price_build_keeps_eligibility_and_updates_only_current_row_hashes(self):
        output=self.fx.candidate()
        self.assertTrue((output/'eligibility.json').is_file(),'price build dropped eligibility.json')
        derived=json.loads((output/'eligibility.json').read_text())
        self.assertEqual(derived['blocked'],self.admission['blocked'])
        self.assertEqual(derived['source_catalog'],self.admission['source_catalog'])
        self.assertEqual(derived['eligible']['001']['source_row_sha256'],
                         self.admission['eligible']['001']['source_row_sha256'])
        import pyarrow.parquet as pq
        items={r['item_id']:r for r in pq.read_table(output/'items.parquet').to_pylist()}
        catalog=SimpleNamespace(version=output.name,manifest=json.loads((output/'manifest.json').read_text()),items=items)
        admission_load(catalog,output)
        self.assertIn('999',catalog.eligibility_blocked)
        self.assertEqual(items['001']['price'],32000)
        self.assertEqual(digest(self.fx.base/'eligibility.json'),
                         json.loads((self.fx.base/'manifest.json').read_text())['eligibility']['sha256'])

    def test_corrupt_source_admission_is_not_silently_dropped(self):
        self.fx.prepare()
        damaged=copy.deepcopy(self.admission)
        damaged['eligible']['001']['current_row_sha256']='0'*64
        write_json(self.fx.base/'eligibility.json',damaged)
        with self.assertRaisesRegex(ValueError,'eligibility'):
            build(self.fx.data,fixtures.NEXT,self.fx.plan,self.fx.input)


if __name__=='__main__':
    unittest.main()
