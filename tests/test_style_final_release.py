import unittest
from tools.style_integration.final_publish import validate_approval


class ExactApprovalTests(unittest.TestCase):
    def test_old_source_approval_does_not_promote_new_candidate(self):
        manifest={'source_sha':'new-source','labels':{'file_sha256':'unchanged-label'}}
        with self.assertRaisesRegex(ValueError,'approval_not_for_this_candidate'):
            validate_approval(manifest,'2b27cc4','unchanged-label')

    def test_changed_label_is_not_covered_by_source_approval(self):
        manifest={'source_sha':'new-source','labels':{'file_sha256':'new-label'}}
        with self.assertRaises(ValueError):validate_approval(manifest,'new-source','old-label')
        validate_approval(manifest,'new-source','new-label')


if __name__=='__main__':unittest.main()
