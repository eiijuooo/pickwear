import copy
import hashlib
import json
import unittest
from common.style_artifact import digest
from common.style_reobservation_source import canonical_binding,verify,ENVELOPE,CONTRACT


class SourceEnvelopeTests(unittest.TestCase):
    def sample(self):
        binding={'item_id':'001','catalog_version':'v','prompt_version':CONTRACT,
                 'prompt_sha256':hashlib.sha256(b'input').hexdigest(),'source_image_sha256':'a'*64}
        job={'item_id':'001','binding':binding,'job_sha256':digest(binding),
             'image':{'sha256':'a'*64},'target_hint':{'category_l1':'pants'},'request_prompt':'input'}
        raw={'status':'ok','binding':binding,'item_id':'001','job_sha256':job['job_sha256'],
             'value':{'target':'unaltered','features':'unaltered'}}
        text=json.dumps(raw)
        return {'status':'ok','binding':canonical_binding(raw,job,'policy'),'value':copy.deepcopy(raw['value']),
          'provenance':{'type':ENVELOPE,'original_receipt_text':text,
            'original_receipt_sha256':hashlib.sha256(text.encode()).hexdigest(),
            'queue_record':job,'queue_record_sha256':digest(job),'execution_policy_sha256':'policy'}}

    def test_additive_binding_preserves_provider_text(self):
        record=self.sample();before=copy.deepcopy(record)
        verify(record,'policy');self.assertEqual(record,before)

    def test_changed_observation_cannot_be_repacked(self):
        record=self.sample();record['value']['features']='invented'
        with self.assertRaisesRegex(ValueError,'response_or_metadata'):verify(record,'policy')

    def test_edited_receipt_rejected(self):
        record=self.sample();record['provenance']['original_receipt_text']+=' '
        with self.assertRaisesRegex(ValueError,'receipt_hash'):verify(record,'policy')

    def test_input_metadata_or_policy_mismatch_rejected(self):
        record=self.sample();record['binding']['image_sha256']='b'*64
        with self.assertRaisesRegex(ValueError,'response_or_metadata'):verify(record,'policy')
        record=self.sample()
        with self.assertRaisesRegex(ValueError,'input_or_policy'):verify(record,'different-policy')


if __name__=='__main__':unittest.main()
