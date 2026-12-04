import unittest
from unittest.mock import patch
from tools.style_integration.release_publish import promote, eligible_reviews, immutable_data, REPRESENTATIVES
from common.style_artifact import REVIEW_SCOPE, RELEASE_SCOPE


class ReleasePlanTests(unittest.TestCase):
    def setUp(self):
        self.cards = [{'id': k, 'evidence_sha256': k+'hash'} for k in REPRESENTATIVES]
        self.records = {k: {'source': 'human', 'decision': 'okay', 'policy_version': 'p',
                           'evidence_sha256': k+'hash'} for k in REPRESENTATIVES}
        self.artifact = {'scope': REVIEW_SCOPE, 'policy_version': 'p',
            'publication_policy': {'approved': False}, 'label_version': 'review',
            'policy_sha256': 'policyhash', 'catalog_manifest_sha256': 'cataloghash',
            'items': {k: {'publication': 'review_candidate', 'human_status': 'unreviewed',
                          'evidence': 'unchanged'} for k in (*REPRESENTATIVES, 'unseen')},
            'source_records': {'raw': 'unchanged'}, 'held': {'bad': 'remains held'}}

    def test_no_implicit_approval(self):
        with self.assertRaisesRegex(ValueError, 'explicit_release'):
            promote(self.artifact, self.records, self.cards, '')

    def test_unselected_or_automation_is_not_human(self):
        self.records.pop(REPRESENTATIVES[0])
        with self.assertRaisesRegex(ValueError, 'review_incomplete'):
            promote(self.artifact, self.records, self.cards, 'unit-test-only')
        self.records[REPRESENTATIVES[0]] = {'source': 'automation', 'decision': 'okay',
            'policy_version': 'p', 'evidence_sha256': REPRESENTATIVES[0]+'hash'}
        with self.assertRaises(ValueError): promote(self.artifact, self.records, self.cards, 'unit-test-only')

    def test_stale_evidence_or_policy_not_reused(self):
        self.records[REPRESENTATIVES[0]]['evidence_sha256'] = 'old'
        self.records[REPRESENTATIVES[1]]['policy_version'] = 'old'
        self.assertEqual(len(eligible_reviews(self.records, self.cards, 'p')), len(REPRESENTATIVES)-2)

    def test_only_metadata_changes_and_unseen_stays_unreviewed(self):
        result = promote(self.artifact, self.records, self.cards, 'unit-test-only')
        self.assertEqual(immutable_data(result), immutable_data(self.artifact))
        self.assertEqual(result['scope'], RELEASE_SCOPE)
        self.assertEqual(result['items']['unseen']['publication'], 'accepted_auto')
        self.assertEqual(result['items']['unseen']['human_status'], 'unreviewed')
        self.assertEqual(result['items'][REPRESENTATIVES[0]]['human_status'], 'reviewed')
        self.assertNotIn('bad', result['items'])
        self.assertFalse(self.artifact['publication_policy']['approved'])

    def test_human_correction_blocks_instead_of_repairing(self):
        self.records['unseen'] = {'source': 'human', 'decision': 'correct', 'policy_version': 'p', 'evidence_sha256': 'h'}
        self.cards.append({'id': 'unseen', 'evidence_sha256': 'h'})
        with self.assertRaisesRegex(ValueError, 'correction_or_hold'):
            promote(self.artifact, self.records, self.cards, 'unit-test-only')

    def test_report_only_commit_keeps_exact_approved_code(self):
        from tools.style_integration.release_publish import approved_source
        with patch('subprocess.run'), patch('subprocess.check_output', return_value='docs/result.md\n'):
            self.assertEqual(approved_source('approved-sha', 'later-doc-sha'), 'approved-sha')
        with patch('subprocess.run'), patch('subprocess.check_output', return_value='common/style_policy.py\n'):
            with self.assertRaisesRegex(ValueError, 'approved_source_changed'):
                approved_source('approved-sha', 'changed-code-sha')


if __name__ == '__main__': unittest.main()
