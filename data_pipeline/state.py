"""Atomic checkpoints and one writer lock shared by all local collection runs."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import time

import pyarrow as pa
import pyarrow.parquet as pq

TEXT_FIELDS = ("item_id", "object_key", "thumb_key", "sha256", "content_type", "status",
               "fetched_at", "source_url", "failure_reason", "last_action")
INTEGER_FIELDS = ("width", "height", "bytes", "attempts")
REPLACE_RETRY_DELAYS_SECONDS = (0.05, 0.1, 0.2, 0.4, 0.8)
WINDOWS_SHARING_ERRORS = {5, 32, 33}
ASSET_SCHEMA = pa.schema([(name, pa.string()) for name in TEXT_FIELDS]
                         + [(name, pa.int64()) for name in INTEGER_FIELDS]
                         + [("reused_original", pa.bool_())])


def atomic_write(path, writer):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            writer(stream)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(len(REPLACE_RETRY_DELAYS_SECONDS) + 1):
            try:
                os.replace(temporary, path)
                break
            except PermissionError as error:
                if (getattr(error, "winerror", None) not in WINDOWS_SHARING_ERRORS
                        or attempt == len(REPLACE_RETRY_DELAYS_SECONDS)):
                    raise
                time.sleep(REPLACE_RETRY_DELAYS_SECONDS[attempt])
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, data):
    body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write(path, lambda stream: stream.write(body))


def write_assets(path, assets):
    table = pa.Table.from_pylist(list(assets.values()), schema=ASSET_SCHEMA)
    atomic_write(path, lambda stream: pq.write_table(table, stream))


def pending(product):
    return {"item_id": product["id"], "source_url": product["image_url"],
            "status": "pending", "last_action": "unprocessed", "failure_reason": None,
            "attempts": 0}


def load_assets(processed, products):
    assets = {product["id"]: pending(product) for product in products}
    path = processed / "assets.parquet"
    previous = pq.read_table(path).to_pylist() if path.exists() else []
    # Per-item journal is newer than the aggregate when interrupted between checkpoints.
    previous.extend(json.loads(path.read_text(encoding="utf-8"))
                    for path in sorted((processed / "m1a_assets").glob("*.json")))
    for asset in previous:
        item_id = asset["item_id"]
        if item_id in assets and asset["source_url"] == assets[item_id]["source_url"]:
            assets[item_id] = asset
    return assets


@contextmanager
def writer_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    stream.seek(0, os.SEEK_END)
    if stream.tell() == 0:
        stream.write(b"0")
        stream.flush()
    stream.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        stream.close()
        raise RuntimeError("another_collection_process_holds_lock") from None
    try:
        yield
    finally:
        stream.close()
