import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pyarrow.parquet as pq

from common.object_store import StoreUnavailable
from data_pipeline.catalog_io import capture_assets, collection_complete
from data_pipeline.s6_import_vectors import validate_vectors, import_vectors
from data_pipeline.s7_index import build_index
from data_pipeline.s8_publish import publish, read_index, validate_artifacts
from data_pipeline.state import write_assets, write_json

TEST_ROOT = Path(__file__).resolve().parent


class VectorTests(unittest.TestCase):
    def test_reject_duplicate_nonfinite_zero_and_unknown_ids(self):
        ids = ["001", "dup", "dup", "nan", "inf", "zero", "unknown", "002"]
        matrix = np.array([[3, 4], [1, 0], [0, 1], [np.nan, 1], [np.inf, 1], [0, 0], [1, 1], [0, 2]], dtype=np.float32)
        accepted, normalized, report = validate_vectors(ids, matrix, set(ids)-{"unknown"}, dimension=2)
        self.assertEqual(accepted, ["001", "002"])
        np.testing.assert_allclose(normalized, [[.6, .8], [0, 1]])
        self.assertEqual(len(report["rejected_rows"]), 6)
        self.assertEqual(report["duplicate_ids"], ["dup"])
        self.assertTrue(np.isnan(matrix[3, 0]))

    def test_shape_dtype_and_id_contracts(self):
        for ids, matrix in (([1], np.ones((1, 2))), (["a"], np.ones((2, 2))),
                            (["a"], np.ones((1, 3))), (["a"], np.ones((1, 2), dtype=int))):
            with self.subTest(ids=ids, shape=matrix.shape):
                with self.assertRaises(ValueError):
                    validate_vectors(ids, matrix, {"a"}, dimension=2)

    def test_missing_exports_are_explicit_empty(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            ids, matrix, report = import_vectors(Path(directory), {"001"})
            self.assertEqual(ids, [])
            self.assertEqual(matrix.shape, (0, 768))
            self.assertEqual(report["warning"], "export_files_missing")

    def test_filter_row_alignment_and_exact_neighbors(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            root = Path(directory)
            ids = ["c", "excluded", "a", "b"]
            vectors = np.array([[1, 0], [0, -1], [.8, .6], [0, 1]], dtype=np.float32)
            items = [{"item_id": key, "curation_status": "rejected" if key == "excluded" else "approved"} for key in ids]
            report = build_index(items, ids, vectors, root)
            self.assertEqual(json.loads((root/"item_ids.json").read_text()), ["c", "a", "b"])
            index = read_index(root/"faiss.index")
            np.testing.assert_array_equal(index.reconstruct_n(0, 3), vectors[[0, 2, 3]])
            rows = pq.read_table(root/"item_neighbors.parquet").to_pylist()
            self.assertEqual(len(rows), 6)
            for key in ("c", "a", "b"):
                self.assertEqual(len([row for row in rows if row["item_id"] == key]), 2)
            self.assertTrue(all(row["item_id"] != row["neighbor_id"] for row in rows))
            self.assertEqual(next(row["neighbor_id"] for row in rows if row["item_id"] == "c" and row["rank"] == 1), "a")

    def test_forty_neighbors_excluding_self_even_with_ties(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            ids = [f"{value:03d}" for value in range(45)]
            vectors = np.tile(np.array([[1, 0]], dtype=np.float32), (len(ids), 1))
            items = [{"item_id": key, "curation_status": "flagged"} for key in ids]
            result = build_index(items, ids, vectors, Path(directory))
            self.assertEqual(result["neighbor_rows"], 45*40)
            rows = pq.read_table(Path(directory)/"item_neighbors.parquet").to_pylist()
            self.assertTrue(all(row["item_id"] != row["neighbor_id"] for row in rows))
            self.assertTrue(all(len({row["neighbor_id"] for row in rows if row["item_id"] == key}) == 40 for key in ids))


class SnapshotTests(unittest.TestCase):
    def test_snapshot_preserved_and_completion_requires_whole_catalog(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            root = Path(directory)
            assets = {"001": {"item_id": "001", "status": "ok"}, "002": {"item_id": "002", "status": "pending"}}
            write_assets(root/"assets.parquet", assets)
            source = {"state": "running", "run_id": "r", "updated_at": "now", "selected_count": 2,
                      "processed_count": 1, "status_counts": {"ok": 1, "pending": 1}}
            write_json(root/"m1a_progress.json", source)
            before = (root/"assets.parquet").read_bytes()
            rows, body, actual_source, metadata = capture_assets(root)
            self.assertEqual(before, body)
            self.assertEqual((root/"assets.parquet").read_bytes(), before)
            self.assertFalse(collection_complete(actual_source, rows, {"001", "002"}))
            actual_source.update(state="completed", processed_count=2)
            self.assertFalse(collection_complete(actual_source, rows, {"001", "002"}))
            rows["002"]["status"] = "not_found"
            self.assertTrue(collection_complete(actual_source, rows, {"001", "002"}))


class FakeStore:
    def __init__(self, fail=False):
        self.fail, self.objects = fail, {}
    def put(self, key, body, kind):
        if self.fail:
            raise StoreUnavailable("unavailable")
        self.objects[key] = body
    def list(self, prefix):
        return {}


class PublicationTests(unittest.TestCase):
    def prepare(self, directory):
        data = Path(directory)
        output = data/"index/v20261116-1200"
        output.mkdir(parents=True)
        (data/"processed").mkdir()
        (data/"index/current").write_text("v20261115-1200\n")
        for name in ("items.parquet", "item_persona_scores.parquet"):
            (output/name).write_bytes(b"new")
            (data/"processed"/name).write_bytes(b"old")
        manifest = {"mode": "final", "collection_complete": True, "published": False,
                    "consistency": {"passed": True}, "run_id": "test",
                    "previous_current": "v20261115-1200"}
        return data, output, manifest

    def test_failed_gates_preserve_current_and_processed(self):
        for field, value in (("mode", "development"), ("collection_complete", False), ("consistency", {"passed": False})):
            with self.subTest(field=field), tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
                data, output, manifest = self.prepare(directory)
                manifest[field] = value
                with self.assertRaises(ValueError):
                    publish(data, output, manifest, FakeStore())
                self.assertEqual((data/"index/current").read_text(), "v20261115-1200\n")
                self.assertEqual((data/"processed/items.parquet").read_bytes(), b"old")

    def test_storage_failure_preserves_current(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            data, output, manifest = self.prepare(directory)
            with self.assertRaises(StoreUnavailable):
                publish(data, output, manifest, FakeStore(fail=True))
            self.assertEqual((data/"index/current").read_text(), "v20261115-1200\n")
            self.assertFalse(manifest["published"])

    def test_success_atomically_replaces_pointer(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            data, output, manifest = self.prepare(directory)
            publish(data, output, manifest, FakeStore())
            self.assertEqual((data/"index/current").read_text(), "v20261116-1200\n")
            self.assertEqual((data/"processed/items.parquet").read_bytes(), b"new")
            self.assertTrue(manifest["published"])

    def test_pointer_write_failure_rolls_back_processed(self):
        from data_pipeline.state import atomic_write
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            data, output, manifest = self.prepare(directory)
            def injected(path, writer):
                if path.name == "current":
                    raise OSError("injected failure")
                return atomic_write(path, writer)
            with patch("data_pipeline.s8_publish.atomic_write", side_effect=injected):
                with self.assertRaises(OSError):
                    publish(data, output, manifest, FakeStore())
            self.assertEqual((data/"index/current").read_text(), "v20261115-1200\n")
            self.assertEqual((data/"processed/items.parquet").read_bytes(), b"old")

    def test_first_release_not_applicable_and_retention_failure(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            root = Path(directory)
            items = [{"item_id": "a", "curation_status": "approved", "has_image": False,
                      "has_embedding": True, "search_text": "shirt"}]
            build_index(items, ["a"], np.array([[1, 0]], dtype=np.float32), root)
            assets = {"a": {"status": "not_found"}}
            first = validate_artifacts(root, items, assets, FakeStore())
            self.assertEqual(first["checks"]["service_retention"]["status"], "N/A")
            later = validate_artifacts(root, items, assets, FakeStore(), previous_service_count=2)
            self.assertEqual(later["checks"]["service_retention"]["status"], "FAIL")
            offline = validate_artifacts(root, items, assets, None)
            self.assertEqual(offline["checks"]["object_original_count"]["status"], "UNVERIFIED")

    def test_archived_objects_require_explicit_inventory_and_do_not_hide_unknown_objects(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as directory:
            root = Path(directory)
            items = [{'item_id':'a','curation_status':'approved','has_image':True,
                      'has_embedding':True,'search_text':'shirt'}]
            build_index(items, ['a'], np.array([[1, 0]], dtype=np.float32), root)
            assets = {'a':{'status':'ok','object_key':'images/original/a','thumb_key':'images/thumb/a'}}
            archive = {'b':{'status':'ok','object_key':'images/original/b','thumb_key':'images/thumb/b'}}
            store = FakeStore()
            store.list = lambda prefix: [prefix+'a', prefix+'b']
            self.assertFalse(validate_artifacts(root, items, assets, store)['passed'])
            self.assertTrue(validate_artifacts(root, items, assets, store, archived_assets=archive)['passed'])
            store.list = lambda prefix: [prefix+'a', prefix+'b', prefix+'unknown']
            self.assertFalse(validate_artifacts(root, items, assets, store, archived_assets=archive)['passed'])


if __name__ == "__main__":
    unittest.main()
