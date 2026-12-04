import copy
import unittest
from common.style_artifact import digest
from common.style_observation_admission import feature_source, PROJECTION, VALIDATION_VERSION
from tools.catalog_final import resume_contract as contract


class TargetObservationAdmissionTests(unittest.TestCase):
    def sample(self, category='pants'):
        item = {'category_l1':category, 'category_l2':'데님' if category=='pants' else '재킷',
                'sub_category_raw':None, 'color':'black'}
        value = {'target':{'status':'identified','kind':'pants' if category=='pants' else 'jacket_coat',
            'view':'whole','outline_visible':True,'surface_visible':True,'closure_visible':True,
            'description':'전체 윤곽이 보이는 검정 옷'},
            'features':{k:'absent' for k in contract.features()}}
        value['features'].update(plain_surface='present',regular_outline='present')
        binding={'contract_version':contract.VERSION,'target_hint_sha256':digest(item)}
        result=contract.validate(value,binding,binding,item)
        label=result['classification'] | {'projection':PROJECTION,'validation_version':VALIDATION_VERSION,
                                         'target_observation':copy.deepcopy(value['target'])}
        return {'binding':binding,'value':value},label,item

    def test_nested_observation_preserved_and_admitted(self):
        raw,label,item=self.sample();before=copy.deepcopy(raw)
        self.assertEqual(feature_source(raw,label,item),raw['value']['features'])
        self.assertEqual(raw,before)

    def test_repacked_pants_fly_rejected_even_with_published_metadata(self):
        raw,label,item=self.sample();raw['value']['features']['concealed_closure']='present'
        label.update(publication='accepted_auto',automatic_validation='passed')
        with self.assertRaisesRegex(ValueError,'pants_concealed_closure'):
            feature_source(raw,label,item)

    def test_covered_jacket_can_remain_eligible(self):
        raw,label,item=self.sample('outer');raw['value']['features']['concealed_closure']='present'
        self.assertEqual(feature_source(raw,label,item)['concealed_closure'],'present')

    def test_partial_source_not_fixed_by_changing_label_target(self):
        raw,label,item=self.sample();raw['value']['target']['view']='partial'
        with self.assertRaisesRegex(ValueError,'target_observation_held'):
            feature_source(raw,label,item)

    def test_unknown_validation_and_different_catalog_hint_rejected(self):
        raw,label,item=self.sample();label['validation_version']='previous'
        with self.assertRaisesRegex(ValueError,'not_pinned'):feature_source(raw,label,item)
        label['validation_version']=VALIDATION_VERSION;item['color']='white'
        with self.assertRaisesRegex(ValueError,'target_hint_catalog_mismatch'):feature_source(raw,label,item)

    def test_hidden_region_cannot_be_rewritten_as_absent(self):
        raw,label,item=self.sample();raw['value']['target']['closure_visible']=False
        label['target_observation']=copy.deepcopy(raw['value']['target'])
        with self.assertRaisesRegex(ValueError,'closure_unverified'):feature_source(raw,label,item)
        raw['value']['features']['concealed_closure']='unobservable'
        self.assertEqual(feature_source(raw,label,item)['concealed_closure'],'unobservable')


if __name__=='__main__':unittest.main()
