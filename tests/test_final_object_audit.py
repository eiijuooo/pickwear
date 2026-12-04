import unittest
from unittest.mock import Mock
from tools.verify_final_objects import list_all


class FinalObjectAuditTests(unittest.TestCase):
    def test_all_pages_and_duplicate_keys_are_retained(self):
        store = Mock()
        store.call.side_effect = [
            {"Contents": [{"Key": "images/original/a.jpg"}], "IsTruncated": True,
             "NextContinuationToken": "page2"},
            {"Contents": [{"Key": "images/original/b.jpg"}, {"Key": "images/original/a.jpg"}],
             "IsTruncated": False}]
        objects, report = list_all(store, "images/original/")
        self.assertEqual(len(objects), 3)
        self.assertEqual(report["pages"], 2)
        self.assertEqual(report["duplicate_keys"], ["images/original/a.jpg"])
        store.call.assert_called_with("list_objects_v2", Prefix="images/original/", ContinuationToken="page2")

    def test_repeated_token_rejected(self):
        store = Mock()
        store.call.return_value = {"IsTruncated": True, "NextContinuationToken": "loop"}
        with self.assertRaisesRegex(ValueError, "repeated_pagination_token"):
            list_all(store, "images/thumb/")
