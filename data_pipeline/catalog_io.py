"""Capture a whole atomic assets checkpoint and record its provenance."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
import pyarrow as pa
import pyarrow.parquet as pq

from data_pipeline.state import atomic_write

SNAPSHOT_ATTEMPTS = 5
SNAPSHOT_WAIT_SECONDS = 0.2


def capture_assets(processed):
    path, progress_path = processed / "assets.parquet", processed / "m1a_progress.json"
    for _ in range(SNAPSHOT_ATTEMPTS):
        before = progress_path.read_bytes()
        body = path.read_bytes()
        after = progress_path.read_bytes()
        if before != after:
            time.sleep(SNAPSHOT_WAIT_SECONDS)
            continue
        rows = pq.read_table(pa.BufferReader(body)).to_pylist()
        source = json.loads(after)
        counts = dict(Counter(row["status"] for row in rows))
        if counts != source["status_counts"]:
            time.sleep(SNAPSHOT_WAIT_SECONDS)
            continue
        ids = [row["item_id"] for row in rows]
        if len(set(ids)) != len(ids) or any(not isinstance(key, str) for key in ids):
            raise ValueError("invalid_assets_ids")
        return {row["item_id"]: row for row in rows}, body, source, {
            "path": str(path.resolve()), "sha256": hashlib.sha256(body).hexdigest(),
            "rows": len(rows), "status_counts": counts,
            "source_progress_sha256": hashlib.sha256(after).hexdigest(),
            "source_run_id": source["run_id"], "source_updated_at": source["updated_at"],
            "snapshot_method": "one immutable Parquet byte buffer; stable progress read and matching counts"}
    raise ValueError("assets_checkpoint_changing_retry_later")


def collection_complete(source, assets, catalog_ids):
    return (source["state"] == "completed" and source["selected_count"] == len(catalog_ids)
            and source["processed_count"] == len(catalog_ids)
            and set(assets) == catalog_ids
            and all(asset["status"] != "pending" for asset in assets.values()))


def write_table(path, rows):
    table = pa.Table.from_pylist(rows)
    atomic_write(path, lambda stream: pq.write_table(table, stream))
