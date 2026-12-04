"""Read MinIO objects and compare their bytes, hashes and thumbnails to assets."""
from collections import Counter
import hashlib
import io
import json
from pathlib import Path

from PIL import Image
import pyarrow.parquet as pq

from common.object_store import ObjectStore, settings
from data_pipeline.state import write_json
from data_pipeline.s3_validate_images import MIN_SHORT_EDGE, THUMBNAIL_EDGE

ROOT = Path(__file__).resolve().parents[1]


def verify():
    config = settings()
    data = Path(config.get("DATA_DIR") or ROOT / "data").resolve()
    store = ObjectStore(config)
    assets = pq.read_table(data / "processed/assets.parquet").to_pylist()
    originals, thumbs = store.list("images/original/"), store.list("images/thumb/")
    issues = []
    expected_originals, expected_thumbs = set(), set()
    for asset in assets:
        if asset.get("object_key"):
            expected_originals.add(asset["object_key"])
            if asset["object_key"] not in originals:
                issues.append([asset["item_id"], "original_missing"])
                continue
            body = store.get(asset["object_key"])
            if len(body) != asset["bytes"] or hashlib.sha256(body).hexdigest() != asset["sha256"]:
                issues.append([asset["item_id"], "original_bytes_or_hash_mismatch"])
        if asset["status"] == "ok":
            expected_thumbs.add(asset["thumb_key"])
            if asset["thumb_key"] not in thumbs:
                issues.append([asset["item_id"], "thumbnail_missing"])
                continue
            with Image.open(io.BytesIO(body)) as original:
                original.load()
                if min(original.size) < MIN_SHORT_EDGE:
                    issues.append([asset["item_id"], "original_too_small"])
            with Image.open(io.BytesIO(store.get(asset["thumb_key"]))) as thumbnail:
                thumbnail.load()
                if thumbnail.format != "WEBP" or max(thumbnail.size) > THUMBNAIL_EDGE:
                    issues.append([asset["item_id"], "invalid_thumbnail"])
    for key in sorted(set(originals) - expected_originals):
        issues.append([key, "unrecorded_original"])
    for key in sorted(set(thumbs) - expected_thumbs):
        issues.append([key, "unrecorded_thumbnail"])
    result = {"passed": not issues, "assets_rows": len(assets),
              "status_counts": dict(Counter(asset["status"] for asset in assets)),
              "original_objects": len(originals), "thumbnail_objects": len(thumbs), "issues": issues,
              "objects": {key: {"etag": obj["ETag"], "size": obj["Size"]}
                          for key, obj in {**originals, **thumbs}.items()}}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(verify())
