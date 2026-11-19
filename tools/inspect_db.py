"""M0: read-only catalog and exported image-vector inspection (SPEC 3, 13.3)."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
from statistics import median

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NEW_ITEM_WINDOW_DAYS = 30
BUNDLE_PATTERN = re.compile(r"세트|셋업|SET|PACK|1\+1", re.IGNORECASE)
DATE_PATTERN = re.compile(r"/(20\d{6})/")
EXPECTED_ROWS = 10410
EXPECTED_CATEGORIES = {"top": 3470, "pants": 3473, "outer": 3467}
EXPECTED_GENDERS = {"women": 4161, "men": 3606, "unisex": 2643}
EXPECTED_MEDIANS = {"top": 49000, "pants": 62190, "outer": 109000}
EXPECTED_COLORS = set("black gray navy brown blue khaki beige white ivory skyblue wine green pink purple red yellow mint orange silver".split())
EXPECTED_BUNDLES = 266
EXPECTED_NEW_ITEMS = 1713
EXPECTED_DIMENSION = 768
EXPECTED_SUBCATEGORIES = 337
EXPECTED_LATEST_DATE = "2026-10-08"
EXPECTED_MISSING_MATERIAL = 1453
EXPECTED_MISSING_LENGTH = 8
SPEC_APPROXIMATE_EMBEDDINGS = 1492


def open_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def registered_date(url):
    match = DATE_PATTERN.search(url or "")
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def is_bundle(name):
    return bool(BUNDLE_PATTERN.search(name or ""))


def summarize_products(rows):
    distributions = {
        column: dict(Counter(row[column] for row in rows))
        for column in ("category", "gender", "color_main", "fit")
    }
    prices = [row["price"] for row in rows if row["price"] is not None]
    dates = [registered_date(row["image_url"]) for row in rows]
    valid_dates = [value for value in dates if value is not None]
    latest = max(valid_dates) if valid_dates else None
    return {
        "row_count": len(rows), "distributions": distributions,
        "price_median": median(prices) if prices else None,
        "price_missing": len(rows) - len(prices),
        "price_median_by_category": {
            category: median(values) if values else None
            for category in distributions["category"]
            for values in [[row["price"] for row in rows
                            if row["category"] == category and row["price"] is not None]]
        },
        "sub_category_distinct": len({row["sub_category"] for row in rows if row["sub_category"] is not None}),
        "missing": {key: sum(row[key] is None or row[key] == "" for row in rows)
                    for key in ("color_main", "length", "material", "color_sub", "image_url", "url")},
        "bundle_count": sum(is_bundle(row["name"]) for row in rows),
        "bundle_definition": BUNDLE_PATTERN.pattern + " (case-insensitive substring)",
        "latest_registered_at": latest.isoformat() if latest else None,
        "unparseable_registered_dates": len(rows) - len(valid_dates),
        "new_item_count": sum((latest - value).days <= NEW_ITEM_WINDOW_DAYS for value in valid_dates),
        "new_item_reference": "catalog latest registered_at; age <= 30 days (not wall-clock)",
        "non_string_product_ids": sum(not isinstance(row["id"], str) for row in rows),
    }


def inspect_database(path):
    with closing(open_readonly(path)) as connection:
        connection.row_factory = sqlite3.Row
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        counts = {name: connection.execute(
            f"SELECT COUNT(*) FROM {quote_identifier(name)}").fetchone()[0] for name in tables}
        columns = [dict(row) for row in connection.execute('PRAGMA table_info("products")')]
        rows = list(connection.execute("SELECT * FROM products"))
        result = {"path": str(Path(path).resolve()), "mode": "ro", "table_rows": counts,
                  "products_columns": columns, "products": summarize_products(rows)}
        return result, {row["id"] for row in rows}


def inspect_vectors(vector_path, ids_path, product_ids):
    vectors = np.load(vector_path, mmap_mode="r", allow_pickle=False)
    if not isinstance(vectors, np.ndarray) or vectors.ndim != 2:
        raise ValueError("Expected a two-dimensional NPY array")
    ids = json.loads(Path(ids_path).read_text(encoding="utf-8-sig"))
    if not isinstance(ids, list) or any(not isinstance(value, str) for value in ids):
        raise ValueError("item_ids.json must be a list of string IDs; no coercion permitted")
    unique_ids = set(ids)
    return {
        "format": "NPY", "dtype": str(vectors.dtype), "dtype_descriptor": vectors.dtype.str,
        "shape": list(vectors.shape), "rows": vectors.shape[0], "dimension": vectors.shape[1],
        "id_count": len(ids), "unique_id_count": len(unique_ids),
        "duplicate_id_count": len(ids) - len(unique_ids),
        "duplicate_ids": sorted(key for key, count in Counter(ids).items() if count > 1),
        "rows_match_ids": vectors.shape[0] == len(ids),
        "nan_count": int(np.isnan(vectors).sum()), "inf_count": int(np.isinf(vectors).sum()),
        "ids_not_in_catalog": sorted(unique_ids - product_ids),
        "catalog_ids_without_embedding": sorted(product_ids - unique_ids),
        "missing_embedding_count": len(product_ids - unique_ids),
        "coverage_percent": len(unique_ids & product_ids) / len(product_ids) * 100 if product_ids else None,
    }


def compare_spec(database, vectors):
    p = database["products"]
    checks = [
        ("13.2 / 3.1", "products rows", p["row_count"], EXPECTED_ROWS, True),
        ("13.2 / 3.1", "category counts", p["distributions"]["category"], EXPECTED_CATEGORIES, True),
        ("13.2 / 3.1", "19 color values", sorted(p["distributions"]["color_main"], key=str), sorted(EXPECTED_COLORS), True),
        ("3.1", "gender counts", p["distributions"]["gender"], EXPECTED_GENDERS, False),
        ("3.1", "category price medians", p["price_median_by_category"], EXPECTED_MEDIANS, False),
        ("3.1", "sub_category distinct", p["sub_category_distinct"], EXPECTED_SUBCATEGORIES, False),
        ("3.1", "latest registered date", p["latest_registered_at"], EXPECTED_LATEST_DATE, False),
        ("3.4", "bundles", p["bundle_count"], EXPECTED_BUNDLES, False),
        ("3.4", "new items", p["new_item_count"], EXPECTED_NEW_ITEMS, False),
        ("3.4", "missing material", p["missing"]["material"], EXPECTED_MISSING_MATERIAL, False),
        ("3.4", "missing length", p["missing"]["length"], EXPECTED_MISSING_LENGTH, False),
        ("3.1 / 14.2", "embedding rows (SPEC approximate)", vectors["rows"], SPEC_APPROXIMATE_EMBEDDINGS, False),
        ("2 / 4.2", "embedding dimension", vectors["dimension"], EXPECTED_DIMENSION, False),
    ]
    return [{"section": section, "check": name, "actual": actual, "expected": expected,
             "status": "PASS" if actual == expected else "FAIL", "m0_acceptance": acceptance}
            for section, name, actual, expected, acceptance in checks]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/raw/catalog_candidate.sqlite")
    parser.add_argument("--vectors", type=Path, default=ROOT / "data/raw/embeddings/item_embeddings.npy")
    parser.add_argument("--ids", type=Path, default=ROOT / "data/raw/embeddings/item_ids.json")
    args = parser.parse_args()
    database, product_ids = inspect_database(args.db)
    vectors = inspect_vectors(args.vectors, args.ids, product_ids)
    result = {"database": database, "vectors": vectors,
              "spec_comparison": compare_spec(database, vectors)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
