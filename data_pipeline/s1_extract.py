"""S1 reads every product and raw payload without touching source files."""
from contextlib import closing
from pathlib import Path
import sqlite3


def extract(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        products = [dict(row) for row in db.execute("SELECT * FROM products ORDER BY id")]
        raw = [dict(row) for row in db.execute("SELECT * FROM catalog_raw_imports")]
    if any(not isinstance(row["id"], str) for row in products):
        raise ValueError("product_ids_must_be_strings")
    return products, raw
