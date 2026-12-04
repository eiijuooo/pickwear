"""Final read-only paginated key audit; requires a completed, unlocked collection."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from common.object_store import ObjectStore
from data_pipeline.catalog_io import capture_assets, collection_complete
from data_pipeline.state import writer_lock, write_json

ROOT = Path(__file__).resolve().parents[1]


def list_all(store, prefix):
    objects, pages, tokens = [], 0, set()
    token = None
    while True:
        arguments = {"Prefix": prefix}
        if token:
            arguments["ContinuationToken"] = token
        page = store.call("list_objects_v2", **arguments)
        pages += 1
        objects.extend(page.get("Contents", []))
        if not page.get("IsTruncated"):
            break
        token = page["NextContinuationToken"]
        if token in tokens:
            raise ValueError("repeated_pagination_token")
        tokens.add(token)
    counts = Counter(obj["Key"] for obj in objects)
    return objects, {"pages": pages, "listed": len(objects), "unique_keys": len(counts),
                     "duplicate_keys": [key for key, count in counts.items() if count > 1]}


def audit():
    data = ROOT / "data"
    with writer_lock(data / "processed/m1a.lock"):
        assets, _, source, snapshot = capture_assets(data / "processed")
        db = data / "raw/catalog_candidate.sqlite"
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
            ids = {row[0] for row in connection.execute("SELECT id FROM products")}
        if not collection_complete(source, assets, ids):
            raise ValueError("collection_not_complete")
        store = ObjectStore()
        checks = {}
        for prefix, field in (("images/original/", "object_key"), ("images/thumb/", "thumb_key")):
            objects, evidence = list_all(store, prefix)
            actual = {o["Key"] for o in objects}
            expected_list = [a[field] for a in assets.values() if a["status"] == "ok"]
            expected = set(expected_list)
            evidence.update(expected_ok=len(expected_list),
                            duplicate_asset_keys=[k for k,v in Counter(expected_list).items() if v > 1],
                            missing_keys=sorted(expected-actual), extra_keys=sorted(actual-expected))
            evidence["passed"] = (len(actual) == len(expected_list) and not evidence["duplicate_keys"]
                                  and not evidence["duplicate_asset_keys"] and actual == expected)
            checks[prefix] = evidence
        _, _, after, after_snapshot = capture_assets(data / "processed")
        result = {"checked_at": datetime.now(timezone.utc).isoformat(), "snapshot": snapshot,
                  "collection_state": source, "checks": checks,
                  "stable_checkpoint": after_snapshot == snapshot and after == source}
        result["passed"] = all(c["passed"] for c in checks.values()) and result["stable_checkpoint"]
        write_json(ROOT / "evaluation/reports/m1b_final_object_audit.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(audit())
