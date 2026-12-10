import copy
import hashlib
import json
import unittest
from common.style_artifact import digest
from common.style_reobservation_source import verify, canonical_binding, REVISION_VALIDATORS
from tests import test_style_reobservation_source as source_examples
from tests import test_style_observation_admission as admission_examples
from common.style_observation_admission import feature_source


class RevisedSourceTests(unittest.TestCase):
    def sample(self, version):
        record = source_examples.SourceEnvelopeTests().sample()
        proof = record['provenance']; original = copy.deepcopy(proof['queue_record'])
        job = copy.deepcopy(original)
        job.update(original_job_sha256=original['job_sha256'], original_queue_record_sha256=digest(original),
                   request_prompt='clearer input without new evidence')
        job['binding'].update(prompt_version=version, validation_version=REVISION_VALIDATORS[version],
                              prompt_sha256=hashlib.sha256(job['request_prompt'].encode()).hexdigest(),
                              original_job_sha256=original['job_sha256'])
        job['job_sha256'] = digest(job['binding'])
        raw = json.loads(proof['original_receipt_text'])
        raw.update(job_sha256=job['job_sha256'], binding=job['binding'])
        text = json.dumps(raw)
        proof.update(queue_record=job, queue_record_sha256=digest(job), original_queue_record=original,
                     original_queue_record_sha256=digest(original), original_receipt_text=text,
                     original_receipt_sha256=hashlib.sha256(text.encode()).hexdigest())
        record['binding'] = canonical_binding(raw,job,'policy')
        return record

    def test_both_revisions_preserve_response_and_original_identity(self):
        for version in REVISION_VALIDATORS:
            record = self.sample(version); before = copy.deepcopy(record)
            verify(record,'policy'); self.assertEqual(record,before)

    def test_original_approval_link_required(self):
        record = self.sample(next(iter(REVISION_VALIDATORS)))
        del record['provenance']['original_queue_record']
        with self.assertRaisesRegex(ValueError,'original_queue_changed'): verify(record,'policy')

    def test_consistently_rehashed_new_image_cannot_expand_approved_input(self):
        record = self.sample(next(iter(REVISION_VALIDATORS))); proof = record['provenance']
        job = proof['queue_record']; job['image']['sha256'] = 'b'*64
        job['binding']['source_image_sha256'] = 'b'*64; job['job_sha256'] = digest(job['binding'])
        raw = json.loads(proof['original_receipt_text']); raw.update(binding=job['binding'],job_sha256=job['job_sha256'])
        proof.update(queue_record_sha256=digest(job),original_receipt_text=json.dumps(raw))
        proof['original_receipt_sha256'] = hashlib.sha256(proof['original_receipt_text'].encode()).hexdigest()
        record['binding'] = canonical_binding(raw,job,'policy')
        with self.assertRaisesRegex(ValueError,'revision_scope_changed'): verify(record,'policy')

    def test_observation_cannot_be_changed_in_envelope(self):
        record = self.sample(next(iter(REVISION_VALIDATORS))); record['value']['features'] = 'fixed'
        with self.assertRaisesRegex(ValueError,'response_or_metadata_changed'): verify(record,'policy')

    def test_versions_keep_partial_and_pants_closure_guards(self):
        for version, validation in REVISION_VALIDATORS.items():
            raw,label,item = admission_examples.TargetObservationAdmissionTests().sample()
            raw['binding']['contract_version'] = version; label['validation_version'] = validation
            self.assertEqual(feature_source(raw,label,item),raw['value']['features'])
            raw['value']['features']['concealed_closure'] = 'present'
            with self.assertRaisesRegex(ValueError,'pants_concealed_closure'): feature_source(raw,label,item)
            raw['value']['features']['concealed_closure'] = 'absent'
            raw['value']['target']['view'] = 'partial'
            with self.assertRaisesRegex(ValueError,'target_observation_held'): feature_source(raw,label,item)


if __name__ == '__main__': unittest.main()
