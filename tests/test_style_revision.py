"""Isolated proposal contracts only, not customer regression or human labels."""
import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from tools.style_revision.paths import POLICY, ROOT, read
from tools.style_revision.contract import schema, provider_schema, validate_value, direct_degree
from tools.style_revision.contract_v3 import schema_v3, validate_v3
from tools.style_revision.review_data import validate_profile, validate_revision
from tools.style_revision.common.ai_gateway import Gateway, ExperimentStopped, MAX_GENERATIONS, MAX_RETRIES, RESERVED_USD, USD_CAP


def fixture():
    policy=read(POLICY);case={'kind':'product','items':['007']}
    observations=[{'evidence_id':'007:'+key,'item_id':'007','feature_id':key,'source':'image','visibility':'present',
                   'catalog_field':'','catalog_value':'','note':'합성 계약 검사 자료; 사람 관찰 아님'} for key in ('sweat_structure','rib_trim','regular_outline')]
    styles={}
    for s in policy['styles']:
        families=set();support=[];counter=[]
        for o in observations:
            family=policy['features'][o['feature_id']]['family']
            if o['feature_id'] in s['strong']+s['support'] and family not in families:
                support.append(o['evidence_id']);families.add(family)
            elif o['feature_id'] in s['counter']:counter.append(o['evidence_id'])
        styles[s['key']]={'degree':direct_degree(s,observations,policy),'support':support,'counter':counter}
    side={'target_ids':['007'],'observations':observations,'styles':styles,'state':'style_evidence','unobserved':[],'conflicts':[],'reason':'synthetic contract fixture'}
    return {'item':side},case,{'007':{'model_input':{'fit':'regular'}}}


class ContractTests(unittest.TestCase):
    def test_complete_typed_contract(self):
        self.assertTrue(validate_value(*fixture())['valid'])

    def test_every_candidate_is_required_in_provider_schema(self):
        s=provider_schema(fixture()[1]);keys=s['properties']['item']['properties']['styles']['required']
        self.assertEqual(set(keys),{s['key'] for s in read(POLICY)['styles']})

    def test_missing_styles_are_held_not_zero_filled(self):
        v,c,p=fixture();del v['item']['styles']['street'];result=validate_value(v,c,p)
        self.assertFalse(result['schema_pass']);self.assertNotIn('street',v['item']['styles'])

    def test_numeric_id_rejected(self):
        v,c,p=fixture();v['item']['target_ids']=[7];self.assertFalse(validate_value(v,c,p)['valid'])

    def test_other_side_observations_blocked(self):
        v,c,p=fixture();side=v['item'];c={'kind':'swap','items':['007','009'],'before':['007'],'after':['009']}
        result=validate_value({'before':side,'after':side},c,{**p,'009':p['007']})
        self.assertIn('after:target_ids_mismatch',result['issues'])
        self.assertIn('after:observation_of_other_side_item',result['issues'])

    def test_same_pocket_does_not_gain_two_evidence_units(self):
        policy=read(POLICY);s=next(s for s in policy['styles'] if s['key']=='street')
        obs=[{'feature_id':x,'source':'image','visibility':'present'} for x in ('utility_pockets','cargo_pockets')]
        self.assertEqual(direct_degree(s,obs,policy),1)

    def test_cross_style_denominator_absent(self):
        policy=read(POLICY);s=next(s for s in policy['styles'] if s['key']=='romantic')
        self.assertEqual(direct_degree(s,[{'feature_id':'sweat_structure','source':'image','visibility':'present'}],policy),0)

    def test_registered_name_is_not_an_image_source(self):
        v,c,p=fixture();v['item']['observations'][0]['catalog_field']='fit'
        self.assertIn('item:image_with_catalog_attribution',validate_value(v,c,p)['issues'])

    def test_catalog_quote_must_exist(self):
        v,c,p=fixture();o=v['item']['observations'][0];o.update(source='catalog',catalog_field='fit',catalog_value='over')
        self.assertIn('item:catalog_quote_mismatch',validate_value(v,c,p)['issues'])

    def test_catalog_only_cannot_supply_direct_bonus(self):
        policy=read(POLICY);s=next(s for s in policy['styles'] if s['key']=='street')
        obs=[{'feature_id':x,'source':'catalog','visibility':'present'} for x in s['strong']]
        self.assertEqual(direct_degree(s,obs,policy),0)

    def test_absent_and_unknown_are_not_positive(self):
        policy=read(POLICY);s=policy['styles'][0]
        for visibility in ('absent','unobservable','conflict'):
            self.assertEqual(direct_degree(s,[{'feature_id':'sweat_structure','source':'image','visibility':visibility}],policy),0)

    def test_counter_direction_checked(self):
        v,c,p=fixture();v['item']['styles']['casual']['counter']=['007:rib_trim']
        self.assertIn('item:casual:wrong_counter_direction',validate_value(v,c,p)['issues'])

    def test_unrecognized_reference_blocked(self):
        v,c,p=fixture();v['item']['styles']['casual']['support']=['rib_trim']
        self.assertIn('item:casual:unknown_evidence',validate_value(v,c,p)['issues'])

    def test_neutral_is_not_unknown(self):
        v,c,p=fixture();v['item']['state']='neutral_basic'
        self.assertIn('item:neutral_without_visible_basis',validate_value(v,c,p)['issues'])

    def test_strict_local_bounds_even_if_wire_bounds_removed(self):
        v,c,p=fixture();v['item']['unobserved']=['x']*20
        self.assertFalse(validate_value(v,c,p)['schema_pass'])

    def test_feature_first_schema_has_independent_style_objects(self):
        v,c,p=fixture();before=copy.deepcopy(v)
        for s in v['item']['styles'].values():s.pop('degree')
        result=validate_v3(v,c,p)
        self.assertTrue(result['valid'])
        self.assertEqual(result['server_projection'],before)
        self.assertTrue(all('degree' not in s for s in v['item']['styles'].values()))

    def test_feature_first_references_are_exact_ids(self):
        v,c,p=fixture()
        for s in v['item']['styles'].values():s.pop('degree')
        v['item']['styles']['casual']['support']=['rib_trim']
        self.assertFalse(validate_v3(v,c,p)['schema_pass'])

    def test_feature_first_still_holds_missing_style(self):
        v,c,p=fixture()
        for s in v['item']['styles'].values():s.pop('degree')
        del v['item']['styles']['street']
        self.assertFalse(validate_v3(v,c,p)['schema_pass'])


class ProfileTests(unittest.TestCase):
    def profile(self,**kwargs):
        return {'user_id':'00000000-0000-4000-8000-000000000001','target_audience':'unisex','styles':[], 'expected_version':0,**kwargs}

    def test_no_implicit_legacy_fields(self):
        self.assertFalse(validate_profile(self.profile())['legacy_applied'])
        with self.assertRaisesRegex(ValueError,'fields_only'):validate_profile({**self.profile(),'persona_scores':{'value':100}})

    def test_unisex_not_all(self):
        self.assertEqual(validate_profile(self.profile())['target_audience'],'unisex')
        with self.assertRaises(ValueError):validate_profile(self.profile(target_audience='all'))

    def test_no_style_default_and_maximum_two(self):
        self.assertEqual(validate_profile(self.profile())['styles'],[])
        self.assertEqual(len(validate_profile(self.profile(styles=['casual','sporty']))['styles']),2)
        with self.assertRaises(ValueError):validate_profile(self.profile(styles=['casual','sporty','street']))

    def test_deferred_style_not_silently_enabled(self):
        with self.assertRaises(ValueError):validate_profile(self.profile(styles=['amekaji']))

    def test_independent_uuid_and_version(self):
        self.assertEqual(validate_profile(self.profile(expected_version=4))['version'],5)
        with self.assertRaises(ValueError):validate_profile(self.profile(user_id='viewer'))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.g=Gateway.__new__(Gateway);self.g.db=sqlite3.connect(':memory:')
        self.g.db.execute('CREATE TABLE calls (id INTEGER PRIMARY KEY,job TEXT,kind TEXT,started TEXT,status TEXT,reserved REAL,actual REAL,payload_sha TEXT,meta TEXT)')
        self.addCleanup(self.g.db.close)

    def test_failed_attempts_consume_allowance(self):
        for i in range(MAX_GENERATIONS):self.g.record(str(i),'generate','h',RESERVED_USD)
        with self.assertRaises(ExperimentStopped):self.g.record('overflow','generate','h',RESERVED_USD)
        self.assertEqual(self.g.stats()['unknown_generation_usage'],MAX_GENERATIONS)

    def test_reservation_under_cap(self):
        self.assertLess(MAX_GENERATIONS*RESERVED_USD,USD_CAP)

    def test_retry_limit(self):
        for i in range(MAX_RETRIES):self.g.record(str(i),'retry','h',RESERVED_USD)
        with self.assertRaisesRegex(ExperimentStopped,'retry_limit'):self.g.record('overflow','retry','h',RESERVED_USD)

    def test_raw_response_saved_before_later_validation_failure(self):
        # Simulate provider HTTP locally; no real call or credential.
        first=Mock(status_code=200);first.json.return_value={'totalTokens':12}
        second=Mock(status_code=200);second.json.return_value={'usageMetadata':{'promptTokenCount':12,'candidatesTokenCount':4},
            'candidates':[{'content':{'parts':[{'text':'{"test":"preserve"}'}]},'finishReason':'STOP'}]}
        self.g.client=Mock();self.g.client.post.side_effect=[first,second];self.g.secret='test-only'
        finish=self.g.finish
        def later_error(call_id,status,meta,actual=None):
            if 'job' in meta:raise RuntimeError('simulated_postprocessing_failure')
            return finish(call_id,status,meta,actual)
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as tmp, patch('tools.style_revision.common.ai_gateway.OUT',Path(tmp)), patch.object(self.g,'finish',side_effect=later_error):
            self.assertEqual(Path(tmp).resolve().parent,(ROOT/'tmp').resolve())
            with self.assertRaisesRegex(RuntimeError,'postprocessing'):self.g.generate('offline-fixture',[{'text':'fixture'}],{'type':'object'})
            receipts=list((Path(tmp)/'provider-receipts').glob('*.json'))
            self.assertEqual(len(receipts),1)
            self.assertEqual(read(receipts[0])['value'],{'test':'preserve'})


if __name__=='__main__':unittest.main()
