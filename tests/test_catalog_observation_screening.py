"""Continuation only narrows the approved queue and keeps strict stop behavior."""
import unittest
from unittest.mock import patch
from tools.catalog_followup import observe_screening as module
from tools.catalog_final.checkpoint import StopRun


class ObservationScreeningTests(unittest.TestCase):
    def test_repeated_ambiguous_feature_contract_stops(self):
        q=module.ScreenedQualityControl()
        r={'stage':'content_hold','issues':['contradiction:plain_surface:large_graphic']}
        q.record(r);self.assertIsNone(q.reason)
        q.record(r);self.assertIn('contradiction',q.reason)

    def test_old_target_contamination_gate_still_stops(self):
        q=module.ScreenedQualityControl()
        for _ in range(2):q.record({'stage':'content_hold','issues':['target_feature_contamination:upper_on_pants']})
        self.assertIn('target_feature_contamination',q.reason)

    def test_first_pilot_cannot_be_recalled(self):
        jobs=[{'item_id':str(i),'question':module.SWEAT_QUESTION,'image':{'sha256':'image'}} for i in range(51)]
        gate={'queue_sha256':'queue','human_review_count':0,'allowed_item_ids':['0'],'rows':[]}
        review={'continue':True,'input_gate_sha256':'hash'}
        with patch.object(module,'read',side_effect=[gate,review]),patch.object(module,'sha',return_value='hash'):
            with self.assertRaisesRegex(StopRun,'expands_or_retries'):module.selected_jobs({'queue_sha256':'queue'},jobs)

    def test_input_hash_and_question_bound(self):
        jobs=[{'item_id':str(i),'question':module.SWEAT_QUESTION,'image':{'sha256':'image'}} for i in range(51)]
        gate={'queue_sha256':'queue','human_review_count':0,'allowed_item_ids':['50'],
              'rows':[{'item_id':'50','image_sha256':'changed'}]}
        review={'continue':True,'input_gate_sha256':'hash'}
        with patch.object(module,'read',side_effect=[gate,review]),patch.object(module,'sha',return_value='hash'):
            with self.assertRaisesRegex(StopRun,'image_binding'):module.selected_jobs({'queue_sha256':'queue'},jobs)


if __name__=='__main__':unittest.main()
