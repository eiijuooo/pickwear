"""Regressions for deadline crossing and durable collection recovery."""
import time
import unittest
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from data_pipeline.s2_store_images import Downloader
from data_pipeline.run_images import process_product, run_locked
from data_pipeline.collection_supervisor import record_exit
from data_pipeline.state import pending, write_json
from common.object_store import StoreUnavailable
from tests.test_image_pipeline import PRODUCT, MemoryStore, downloader, picture
from common.category_l2 import category_l2, match_rule


class RecoveryTests(unittest.TestCase):
    def test_fur_word_and_jumper_substring_are_distinct(self):
        for text in ("점퍼", "항공점퍼", "항공 점퍼", "야상점퍼", "야구점퍼"):
            self.assertEqual(category_l2("outer", text), "재킷/점퍼")
        for text in ("퍼", "퍼 재킷", "퍼 점퍼", "점퍼 퍼", "플리스 점퍼", "무스탕 점퍼"):
            self.assertEqual(category_l2("outer", text), "플리스/무스탕")
        self.assertEqual(category_l2("outer", "후드 퍼 점퍼"), "후드집업")
        self.assertEqual(category_l2("outer", "패딩 퍼 점퍼"), "패딩")
        self.assertEqual(match_rule("outer", "퍼 점퍼")["keyword"], "퍼")

    def test_deadline_crossing_never_sleeps_negative(self):
        # The old loop checks the clock twice; scheduling can cross the deadline.
        readings = iter([0.0, 0.499999, 0.500001, 0.6])
        collector = Downloader(clock=lambda: next(readings), sleep=time.sleep)
        collector.wait(0.5)

    def test_final_404_reused_but_changed_url_retried(self):
        fetcher, _, opener = downloader([picture()])
        old = {**pending(PRODUCT), "status": "not_found", "failure_reason": "not_found", "attempts": 4}
        asset, _ = process_product(PRODUCT, old, MemoryStore(), fetcher)
        self.assertEqual((asset["last_action"], asset["attempts"], opener.calls),
                         ("skipped_final_failure", 4, 0))
        old["source_url"] = "changed"
        asset, _ = process_product(PRODUCT, old, MemoryStore(), fetcher)
        self.assertEqual((asset["status"], opener.calls), ("ok", 1))

    def test_infrastructure_and_unexpected_valueerror_not_invalid(self):
        for error in (StoreUnavailable(), PermissionError(), ValueError("unexpected")):
            fetcher, _, _ = downloader([picture()])
            with patch("data_pipeline.run_images.store_image", side_effect=error):
                with self.assertRaises(type(error)):
                    process_product(PRODUCT, pending(PRODUCT), MemoryStore(), fetcher)

    def test_abnormal_worker_exit_preserves_assets_and_records_failure(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            root = Path(directory)
            assets = root / "assets.parquet"
            assets.write_bytes(b"checkpoint")
            state = {"state": "running", "supervisor_pid": 123, "processed_count": 25}
            write_json(root / "m1a_progress.json", state)
            record_exit(root, 999, 1)
            self.assertEqual(json.loads((root / "m1a_progress.json").read_text())["state"], "running")
            record_exit(root, 123, 1)
            saved = json.loads((root / "m1a_progress.json").read_text())
            self.assertEqual((saved["state"], saved["processed_count"]), ("failed", 25))
            self.assertEqual(assets.read_bytes(), b"checkpoint")

    def test_store_outage_saves_pending_checkpoint_and_failure_state(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            data = Path(directory)
            store = MemoryStore()
            store.ensure_bucket = lambda: None
            args = SimpleNamespace(limit=None, from_dir=None, start_id=None)
            with patch("data_pipeline.run_images.extract", return_value=([PRODUCT], [])), \
                    patch("data_pipeline.run_images.ObjectStore", return_value=store), \
                    patch("data_pipeline.run_images.process_product", side_effect=StoreUnavailable()), \
                    patch("builtins.print"):
                code = run_locked(args, data, data / "processed", data / "processed/m1a.stop")
            saved = json.loads((data / "processed/m1a_progress.json").read_text())
            self.assertEqual((code, saved["state"]), (1, "blocked_object_store"))
            self.assertEqual(saved["status_counts"], {"pending": 1})
            self.assertEqual(saved["termination"]["item_id"], PRODUCT["id"])
            self.assertTrue((data / "processed/assets.parquet").exists())


if __name__ == "__main__":
    unittest.main()
