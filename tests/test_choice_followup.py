"""Finite diagnostic assertions; no new recommendation policy or network."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/v1-choice-followup-20261125'


@unittest.skipUnless((OUT/'analysis.json').exists(),'Local finite evidence is not in Git')
class FollowupEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis=json.loads((OUT/'analysis.json').read_text(encoding='utf-8'))
        cls.season=json.loads((OUT/'historical-season.json').read_text(encoding='utf-8'))

    def test_top_exists_but_reserved_budget_excludes_pool(self):
        for pair in self.analysis['missing_top'].values():
            current=pair['current']
            self.assertEqual(current['anchor_remaining'],21000)
            self.assertEqual(len(current['affordable_catalog_tops']),92)
            cheapest=current['affordable_catalog_tops'][0]
            self.assertEqual((cheapest['item_id'],cheapest['price']),('4707885',8900))
            self.assertNotIn(cheapest['item_id'],[r['item_id'] for r in current['O3']['top']])
            decisions=[r for r in current['O5_budget_attempts'] if r['assembly_index']==0 and r['slot']=='top']
            self.assertEqual(len(decisions),15)
            self.assertTrue(all(r['reserved_later']==11900 and not r['fits_reserved_budget'] for r in decisions))
            self.assertLessEqual(179000+8900+11900,200000)

    def test_existing_no_outer_option_preserves_anchor_and_allows_top_swap(self):
        for pair in self.analysis['missing_top'].values():
            alternate=pair['existing_no_outer_option']
            self.assertEqual(alternate['summary']['sets_with_top'],3)
            self.assertEqual(alternate['summary']['swappable_top_sets'],3)
            for rows,swap in zip(alternate['board']['sets'],alternate['swaps']):
                self.assertEqual([r['item_id'] for r in rows if r['locked']],['1734014'])
                self.assertEqual({r['slot'] for r in rows},{'top','bottom'})
                self.assertTrue(all(r['set_total_price']==179000+r['price']<=200000 for r in swap['alternatives']))

    def test_season_soft_keeps_shorts_and_explicit_filter_excludes_them(self):
        self.assertTrue(self.season['historical_output_reproduced'])
        soft=self.season['runs']['fall_soft']['board']['sets']
        hard=self.season['runs']['fall_filter_proposal']['board']['sets']
        self.assertTrue(any([r['item_id'] for r in rows]==['4940628','6519198','4693802'] for rows in soft))
        self.assertTrue(all('fall' in r['season'] for rows in hard for r in rows))
        for run in self.season['runs'].values():
            self.assertEqual(run['summary']['sets'],3)
            self.assertEqual(run['summary']['swappable_top_sets'],3)

    def test_prior_materials_not_replaced_and_no_provider_calls(self):
        root=ROOT/'output/v1-choice-preview-20261125'
        backup=OUT/'preview-before'
        for name in ['data.json','manifest.json']:
            self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),hashlib.sha256((backup/name).read_bytes()).hexdigest())
        self.assertEqual(self.analysis['provider_calls'],0)
        self.assertEqual(self.season['provider_calls'],0)


if __name__=='__main__':unittest.main()
