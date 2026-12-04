import unittest
from types import SimpleNamespace
from common.style_policy import StyleStore,policy,calculate


class ScopeTests(unittest.TestCase):
    def store(self):
        s=StyleStore.__new__(StyleStore);s.definition=policy();s.scope='unit';s.bonus=.02
        def obs(**values):return {k:values.get(k,'unobservable') for k in s.definition['features']}
        s.labels={'neutral':calculate(obs(plain_surface='present')),
                  'work':calculate(obs(utility_pockets='present',straight_work_cut='present'))}
        s.artifact={'held_item_ids':['hold']};s.catalog=SimpleNamespace(items={'neutral':{},'work':{},'hold':{},'new':{}})
        return s
    def test_missing_neutral_hold_distinct(self):
        s=self.store()
        self.assertEqual([s.evidence(k,['workwear'])['status'] for k in ('new','hold','neutral','work')],['unlabeled','held','neutral_basic','style_evidence'])
        self.assertEqual(s.support_counts()['minimal'],0)
    def test_coverage_does_not_invent_support_for_missing_or_neutral(self):
        s=self.store();rows=[{'item_id':k,'score':1} for k in s.catalog.items]
        c=s.coverage(rows,['workwear'])
        self.assertEqual(c['direct_match_count'],1)
        self.assertEqual(c['states']['held'],1)
        self.assertEqual(c['states']['unlabeled'],1)
        self.assertEqual(s.coverage(rows,['minimal'])['direct_match_count'],0)
        self.assertTrue(all(r['style_bonus']==0 for r in s.reorder(rows,['minimal'])))
