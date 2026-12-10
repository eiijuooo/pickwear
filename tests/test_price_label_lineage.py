"""Price-only catalog lineage preserves observations from multiple published versions."""
from types import SimpleNamespace
import unittest

from common.catalog_admission import inherited_observation
from common.style_artifact import digest


class PriceLabelLineageTests(unittest.TestCase):
    def setUp(self):
        self.label = {'item_id':'001','observations':{'plain_surface':'present'}}
        self.catalog = SimpleNamespace(
            items={'001':{'source_image_url':'https://example.test/001.jpg'}},
            eligibility_base_version='v20261125-0215',
            eligibility_label_sources={'001':{
                'source_catalog':'v20261203-1935',
                'label_sha256':digest(self.label),
                'source_image_url':'https://example.test/001.jpg'}})

    def test_price_derivative_accepts_only_the_exact_original_catalog_and_label(self):
        self.assertTrue(inherited_observation(self.catalog,'001',self.label,
                        {'catalog_version':'v20261203-1935'}))
        self.assertFalse(inherited_observation(self.catalog,'001',self.label,
                         {'catalog_version':'v20261125-0215'}))
        changed={**self.label,'observations':{'plain_surface':'absent'}}
        self.assertFalse(inherited_observation(self.catalog,'001',changed,
                         {'catalog_version':'v20261203-1935'}))

    def test_image_change_cannot_reuse_the_previous_observation(self):
        self.catalog.items['001']['source_image_url']='https://example.test/new.jpg'
        self.assertFalse(inherited_observation(self.catalog,'001',self.label,
                         {'catalog_version':'v20261203-1935'}))

    def test_legacy_lineage_without_per_item_version_keeps_existing_contract(self):
        self.catalog.eligibility_label_sources['001'].pop('source_catalog')
        self.assertTrue(inherited_observation(self.catalog,'001',self.label,
                        {'catalog_version':'v20261125-0215'}))
        self.assertFalse(inherited_observation(self.catalog,'001',self.label,
                         {'catalog_version':'v20261203-1935'}))


if __name__=='__main__':
    unittest.main()
