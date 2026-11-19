import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import numpy as np

from tools.inspect_db import (inspect_vectors, is_bundle, open_readonly,
                              registered_date, summarize_products)


class InspectionTests(unittest.TestCase):
    def test_readonly_rejects_write_and_missing_database(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            path = Path(directory) / "catalog.sqlite"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE example (id TEXT)")
            connection.close()
            before = path.read_bytes()
            connection = open_readonly(path)
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    connection.execute("INSERT INTO example VALUES ('001')")
            finally:
                connection.close()
            self.assertEqual(before, path.read_bytes())
            missing = Path(directory) / "missing.sqlite"
            with self.assertRaises(sqlite3.OperationalError):
                open_readonly(missing)
            self.assertFalse(missing.exists())

    def test_bundle_terms_and_case(self):
        for name in ("세트", "셋업", "set", "Pack", "1+1"):
            with self.subTest(name=name):
                self.assertTrue(is_bundle(name))
        self.assertFalse(is_bundle("티셔츠"))
        self.assertFalse(is_bundle(None))

    def test_dates_and_inclusive_catalog_relative_window(self):
        self.assertIsNone(registered_date("/20260230/image.jpg"))
        self.assertIsNone(registered_date("/image.jpg"))
        rows = []
        for index, date in enumerate(("20261008", "20260908", "20260907")):
            rows.append(dict(id=f"00{index}", name="shirt", category="top", gender="unisex",
                             color_main="black", fit="regular", price=100 + index * 100,
                             image_url=f"https://example.test/{date}/image.jpg", url="url",
                             sub_category="shirt", length=None, material=None, color_sub=None))
        summary = summarize_products(rows)
        self.assertEqual(summary["new_item_count"], 2)
        self.assertEqual(summary["price_median"], 200)
        self.assertEqual(summary["non_string_product_ids"], 0)

    def test_vector_anomalies_and_string_ids(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            vectors = Path(directory) / "vectors.npy"
            ids = Path(directory) / "ids.json"
            np.save(vectors, np.array([[float("nan"), 0], [1, float("inf")]], dtype=np.float32))
            ids.write_text(json.dumps(["001", "001", "unknown"]))
            result = inspect_vectors(vectors, ids, {"001", "002"})
            self.assertEqual(result["duplicate_id_count"], 1)
            self.assertFalse(result["rows_match_ids"])
            self.assertEqual(result["nan_count"], 1)
            self.assertEqual(result["inf_count"], 1)
            self.assertEqual(result["ids_not_in_catalog"], ["unknown"])
            self.assertEqual(result["catalog_ids_without_embedding"], ["002"])
            ids.write_text("[1]")
            with self.assertRaises(ValueError):
                inspect_vectors(vectors, ids, {"001"})


if __name__ == "__main__":
    unittest.main()
