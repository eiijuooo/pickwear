import unittest
from types import SimpleNamespace
from common.style_policy import StyleStore,validate_selection,policy
from common.style_selection import active_ids,selection_context


class SelectionScopeTests(unittest.TestCase):
    def test_legacy_ids_survive_without_substitution(self):
        for ids in [['minimal'],['minimal','classic']]:
            self.assertEqual(set(validate_selection(ids)),set(ids))
            context=selection_context(ids)
            self.assertEqual(context['inactive_style_ids'],['minimal'])
            self.assertEqual(context['effective_style_ids'],[k for k in ids if k!='minimal'])
            self.assertIn('minimal',ids)

    def test_inactive_evidence_cannot_add_bonus_even_with_a_future_label(self):
        store=StyleStore.__new__(StyleStore);store.bonus=.02;store.scope='test';store.artifact={}
        store.labels={'a':{'state':'style_evidence','styles':{'minimal':{'degree':3},'classic':{'degree':2}}}}
        self.assertEqual(store.evidence('a',['minimal'])['support'],0)
        self.assertEqual(store.evidence('a',['minimal','classic'])['matched_styles'],['classic'])
        self.assertEqual(store.reorder([{'item_id':'a','score':.5}],['minimal'])[0]['combined_score'],.5)
        self.assertEqual(store.reorder([{'item_id':'a','score':.5}],['classic']),
                         store.reorder([{'item_id':'a','score':.5}],['minimal','classic']))

    def test_observation_policy_and_historical_identifier_retained(self):
        p=policy();self.assertEqual(p['version'],'style-v2-20261130-r2')
        self.assertEqual(len(p['styles']),7)
        self.assertEqual(len(active_ids([s['key'] for s in p['styles']])),6)

    def test_gateway_preserves_saved_ids_but_sends_only_active_ids_to_old_rec(self):
        from unittest.mock import patch
        from api_gateway.style_profiles import guard
        prefs={'preference_mode':'style_v2','target_audience':'women','style_ids':['minimal','classic']}
        store=SimpleNamespace(version='r2',label_version='l1',context=lambda p,v:{'feature_version':v})
        svc=SimpleNamespace(styles=store,catalog=SimpleNamespace(version='v25'))
        params={'preference_mode':'style_v2','expected_feature_version':4,'policy_version':'r2',
                'label_version':'l1','expected_catalog_version':'v25'}
        with patch('api_gateway.style_profiles.enabled',return_value=True):
            outgoing=guard(svc,params,{'preferences':prefs,'feature_version':4})
        self.assertEqual(outgoing['style_ids'],['classic'])
        self.assertEqual(prefs['style_ids'],['minimal','classic'])


if __name__=='__main__':unittest.main()
