import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from email.message import Message

from PIL import Image
import pyarrow.parquet as pq

from common.object_store import StoreUnavailable
from data_pipeline.run_images import process_product
from data_pipeline.s1_extract import extract
from data_pipeline.s2_store_images import Downloader, ImageFetchError, StopRequested
from data_pipeline.s3_validate_images import InvalidImage, validate_image
from data_pipeline.state import (atomic_write, load_assets, pending, write_assets,
                                 write_json, writer_lock)

TEST_ROOT = Path(__file__).resolve().parent
PRODUCT = {"id": "001", "image_url": "https://image.msscdn.net/images/001.jpg"}


def picture(size=(400, 600), fmt="JPEG"):
    stream = io.BytesIO()
    Image.new("RGB", size, "navy").save(stream, format=fmt)
    return stream.getvalue()


class MemoryStore:
    def __init__(self):
        self.objects, self.put_count = {}, 0

    def head(self, key):
        if key not in self.objects:
            return None
        body, kind, metadata = self.objects[key]
        return {"ContentLength": len(body), "ContentType": kind, "Metadata": metadata}

    def put(self, key, body, kind, **metadata):
        self.put_count += 1
        self.objects[key] = body, kind, {**metadata, "sha256": hashlib.sha256(body).hexdigest()}

    def get(self, key):
        return self.objects[key][0]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeOpener:
    def __init__(self, responses):
        self.responses, self.calls = iter(responses), 0

    def open(self, request, timeout):
        self.calls += 1
        value = next(self.responses)
        if isinstance(value, Exception):
            raise value
        stream = io.BytesIO(value)
        stream.headers = Message()
        stream.headers["Content-Type"] = "image/jpeg"
        return stream


def downloader(responses):
    clock, log, opener = FakeClock(), [], FakeOpener(responses)
    return Downloader(clock=clock.clock, sleep=clock.sleep, log=log.append, opener=opener), log, opener


class ImagePipelineTests(unittest.TestCase):
    def test_normal_image_thumbnail_and_original_preservation(self):
        body = picture()
        fetcher, _, opener = downloader([body])
        store = MemoryStore()
        asset, _ = process_product(PRODUCT, pending(PRODUCT), store, fetcher)
        self.assertEqual(asset["status"], "ok")
        self.assertEqual(store.get(asset["object_key"]), body)
        self.assertEqual((asset["width"], asset["height"]), (400, 600))
        with Image.open(io.BytesIO(store.get(asset["thumb_key"]))) as thumb:
            self.assertEqual(thumb.format, "WEBP")
            self.assertEqual(thumb.size, (200, 300))
        self.assertEqual(opener.calls, 1)

    def test_rerun_skips_both_http_and_object_put(self):
        fetcher, _, opener = downloader([picture()])
        store = MemoryStore()
        asset, _ = process_product(PRODUCT, pending(PRODUCT), store, fetcher)
        second, _ = process_product(PRODUCT, asset, store, fetcher)
        self.assertEqual(second["last_action"], "skipped")
        self.assertEqual(opener.calls, 1)
        self.assertEqual(store.put_count, 2)
        self.assertEqual(len(store.objects), 2)

    def test_recover_original_after_interruption_without_http(self):
        fetcher, _, opener = downloader([picture()])
        store = MemoryStore()
        with patch("data_pipeline.run_images.validate_and_store", side_effect=StoreUnavailable()):
            with self.assertRaises(StoreUnavailable):
                process_product(PRODUCT, pending(PRODUCT), store, fetcher)
        asset, _ = process_product(PRODUCT, pending(PRODUCT), store, fetcher)
        self.assertEqual(asset["last_action"], "recovered")
        self.assertEqual(opener.calls, 1)

    def test_404_retries_three_times_and_records_failure(self):
        errors = [HTTPError(PRODUCT["image_url"], 404, "missing", {}, None) for _ in range(4)]
        fetcher, log, opener = downloader(errors)
        asset, _ = process_product(PRODUCT, pending(PRODUCT), MemoryStore(), fetcher)
        self.assertEqual(asset["status"], "not_found")
        self.assertEqual(asset["failure_reason"], "not_found")
        self.assertEqual(opener.calls, 4)
        self.assertEqual([event["monotonic"] for event in log], [0, 1, 3, 7])

    def test_retry_then_success_and_rate_limit_across_items(self):
        error = HTTPError(PRODUCT["image_url"], 503, "busy", {}, None)
        fetcher, log, _ = downloader([error, picture(), picture(), picture()])
        for _ in range(3):
            fetcher.fetch(PRODUCT["image_url"], PRODUCT["id"])
        times = [event["monotonic"] for event in log]
        self.assertEqual(times[:2], [0, 1])
        for earlier, later in zip(times, times[1:]):
            self.assertGreaterEqual(later - earlier + 1e-9, 0.51)
        for now in times:
            self.assertLessEqual(sum(now <= value < now + 1 for value in times), 2)

    def test_corrupt_and_small_images_record_invalid(self):
        for body, reason in ((b"not an image", "decode_failed"), (picture((199, 300)), "short_edge_below_200")):
            with self.subTest(reason=reason):
                fetcher, _, _ = downloader([body])
                store = MemoryStore()
                asset, _ = process_product(PRODUCT, pending(PRODUCT), store, fetcher)
                self.assertEqual(asset["status"], "invalid")
                self.assertEqual(asset["failure_reason"], reason)
                self.assertEqual(len(store.objects), 1)

    def test_exactly_200px_is_valid(self):
        self.assertEqual(validate_image(picture((200, 300)))[1:3], (200, 300))

    def test_from_dir_and_missing_local_no_http(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            path = Path(directory)
            fetcher, _, opener = downloader([])
            asset, _ = process_product(PRODUCT, pending(PRODUCT), MemoryStore(), fetcher, path)
            self.assertEqual(asset["failure_reason"], "local_image_missing")
            (path / "001.png").write_bytes(picture(fmt="PNG"))
            asset, _ = process_product(PRODUCT, pending(PRODUCT), MemoryStore(), fetcher, path)
            self.assertEqual(asset["status"], "ok")
            self.assertEqual(asset["content_type"], "image/png")
            self.assertEqual(opener.calls, 0)

    def test_disallow_product_page_and_redirect(self):
        fetcher, _, opener = downloader([])
        with self.assertRaises(ImageFetchError):
            fetcher.fetch("https://www.musinsa.com/products/001", "001")
        self.assertEqual(opener.calls, 0)
        from data_pipeline.s2_store_images import NoRedirect
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://www.musinsa.com"))

    def test_stop_interrupts_backoff(self):
        fetcher, _, opener = downloader([])
        fetcher.stop = lambda: True
        with self.assertRaises(StopRequested):
            fetcher.fetch(PRODUCT["image_url"], "001")
        self.assertEqual(opener.calls, 0)

    def test_atomic_checkpoint_survives_failed_write_and_replays_journal(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            root = Path(directory)
            path = root / "assets.parquet"
            original = pending(PRODUCT)
            write_assets(path, {"001": original})
            before = path.read_bytes()
            def fail(stream):
                stream.write(b"partial")
                raise OSError("interrupted")
            with self.assertRaises(OSError):
                atomic_write(path, fail)
            self.assertEqual(path.read_bytes(), before)
            updated = {**original, "status": "not_found", "failure_reason": "not_found"}
            write_json(root / "m1a_assets/001.json", updated)
            self.assertEqual(load_assets(root, [PRODUCT])["001"], updated)
            self.assertEqual(pq.read_table(path).num_rows, 1)

    def test_single_writer_lock(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            lock = Path(directory) / "collection.lock"
            with writer_lock(lock):
                with self.assertRaises(RuntimeError):
                    with writer_lock(lock):
                        self.fail("second writer acquired lock")
            with writer_lock(lock):
                pass

    def test_s1_reads_all_rows_and_payload_without_modifying_db(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            path = Path(directory) / "catalog.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE products (id TEXT, image_url TEXT)")
            db.executemany("INSERT INTO products VALUES (?,?)", [("001", "a"), ("002", "b")])
            db.execute("CREATE TABLE catalog_raw_imports (payload TEXT)")
            db.execute("INSERT INTO catalog_raw_imports VALUES ('{}')")
            db.commit()
            db.close()
            before = path.read_bytes()
            products, raw = extract(path)
            self.assertEqual([p["id"] for p in products], ["001", "002"])
            self.assertEqual(len(raw), 1)
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
