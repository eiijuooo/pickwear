"""Validation gates and atomic current replacement. Never publish a dev build."""
import json
from pathlib import Path
import re
import faiss
import numpy as np
import pyarrow.parquet as pq

from common.object_store import StoreUnavailable
from data_pipeline.s6_import_vectors import NORM_TOLERANCE
from data_pipeline.s7_index import NEIGHBOR_COUNT
from data_pipeline.state import atomic_write, write_json

MIN_SERVICE_RATIO = 0.90
VERSION_PATTERN = re.compile(r"v\d{8}-\d{4}\Z")
PROCESSED_FILES = ("items.parquet", "item_persona_scores.parquet")


def read_index(path):
    return faiss.deserialize_index(np.frombuffer(path.read_bytes(), dtype=np.uint8).copy())


def validate_artifacts(output, items, assets, store, previous_service_count=None, archived_assets=None):
    ids = json.loads((output / "item_ids.json").read_text(encoding="utf-8"))
    matrix = np.load(output / "item_embeddings.npy", allow_pickle=False)
    index = read_index(output / "faiss.index")
    neighbors = pq.read_table(output / "item_neighbors.parquet").to_pylist()
    expected_ids = {item["item_id"] for item in items
                    if item["has_embedding"] and item["curation_status"] in ("approved", "flagged")}
    keys_ok = {asset["object_key"] for asset in assets.values() if asset["status"] == "ok"}
    expected_thumbs = {asset["thumb_key"] for asset in assets.values() if asset["status"] == "ok"}
    # Explicit archived inventory is retained for provenance and saved snapshots.
    # It never becomes a runtime product and does not excuse unrecorded objects.
    archived = [a for a in (archived_assets or {}).values() if a['status'] == 'ok']
    all_keys = keys_ok | {a['object_key'] for a in archived}
    all_thumbs = expected_thumbs | {a['thumb_key'] for a in archived}
    image_count = sum(item["has_image"] for item in items)
    service_count = sum(item["curation_status"] != "rejected" for item in items)
    checks = {}
    def check(name, passed, **details):
        checks[name] = {"status": "PASS" if passed else "FAIL", **details}
    check("image_item_asset_count", image_count == len(keys_ok), items=image_count, assets_ok=len(keys_ok))
    check("index_count", index.ntotal == len(ids) == len(matrix), index=index.ntotal, ids=len(ids), rows=len(matrix))
    check("index_ids", len(ids) == len(set(ids)) and set(ids) == expected_ids)
    check("vector_norms", bool(np.isfinite(matrix).all() and np.allclose(
        np.linalg.norm(matrix, axis=1), 1, atol=NORM_TOLERANCE)))
    check("faiss_row_alignment", index.d == matrix.shape[1] and np.array_equal(
        index.reconstruct_n(0, index.ntotal), matrix))
    expected_neighbor_count = min(NEIGHBOR_COUNT, max(0, len(ids)-1))
    grouped = {key: [] for key in ids}
    for row in neighbors:
        if row["item_id"] in grouped:
            grouped[row["item_id"]].append(row)
    ids_set = set(ids)
    valid_neighbors = len(neighbors) == len(ids) * expected_neighbor_count
    for key, rows in grouped.items():
        valid_neighbors &= (len(rows) == expected_neighbor_count
                            and len({row["neighbor_id"] for row in rows}) == len(rows)
                            and [row["rank"] for row in rows] == list(range(1, len(rows)+1))
                            and all(row["neighbor_id"] != key and row["neighbor_id"] in ids_set for row in rows)
                            and all(a["similarity"] >= b["similarity"] for a, b in zip(rows, rows[1:])))
    check("neighbors", bool(valid_neighbors), rows=len(neighbors))
    check("search_text", all(isinstance(item["search_text"], str) and item["search_text"].strip()
                             and item["search_text"] == item["search_text"].lower() for item in items))
    if previous_service_count is None:
        checks["service_retention"] = {"status": "N/A", "reason": "first_publication_no_previous_version",
                                       "current_service_count": service_count}
    else:
        check("service_retention", service_count >= previous_service_count * MIN_SERVICE_RATIO,
              previous=previous_service_count, current=service_count, minimum_ratio=MIN_SERVICE_RATIO)
    try:
        if store is None:
            raise StoreUnavailable()
        originals = store.list("images/original/")
        thumbs = store.list("images/thumb/")
        check("object_original_count", len(originals) == len(all_keys) and len(keys_ok) == image_count,
              objects_original=len(originals), assets_ok=len(keys_ok), items_with_image=image_count,
              retained_archive_objects=len(all_keys-keys_ok))
        check("object_keys", set(originals) == all_keys and set(thumbs) == all_thumbs,
              unrecorded_originals=sorted(set(originals)-all_keys), missing_originals=sorted(all_keys-set(originals)))
    except StoreUnavailable:
        checks["object_original_count"] = {"status": "UNVERIFIED", "reason": "object_store_unavailable"}
        checks["object_keys"] = {"status": "UNVERIFIED", "reason": "object_store_unavailable"}
    return {"passed": all(value["status"] in ("PASS", "N/A") for value in checks.values()), "checks": checks}


def publish(data, output, manifest, store):
    if (manifest["mode"] != "final" or not manifest["collection_complete"]
            or not manifest["consistency"]["passed"]):
        raise ValueError("publication_gates_failed_current_preserved")
    version = output.name
    if not VERSION_PATTERN.fullmatch(version) or output.parent.resolve() != (data / "index").resolve():
        raise ValueError("invalid_version_path")
    current = data / "index/current"
    previous_pointer = current.read_bytes() if current.exists() else None
    expected_previous = manifest.get("previous_current")
    if (previous_pointer.decode().strip() if previous_pointer else None) != expected_previous:
        raise ValueError("current_changed_during_build")
    processed = data / "processed"
    backups = {name: (processed / name).read_bytes() if (processed / name).exists() else None
               for name in PROCESSED_FILES}
    manifest["published"] = True
    try:
        write_json(output / "manifest.json", manifest)
        store.put(f"runs/{manifest['run_id']}/manifest.json", (output / "manifest.json").read_bytes(), "application/json")
        for name in PROCESSED_FILES:
            body = (output / name).read_bytes()
            atomic_write(processed / name, lambda stream, body=body: stream.write(body))
        atomic_write(current, lambda stream: stream.write((version + "\n").encode()))
    except Exception:
        for name, body in backups.items():
            if body is None:
                (processed / name).unlink(missing_ok=True)
            else:
                atomic_write(processed / name, lambda stream, body=body: stream.write(body))
        manifest["published"] = False
        write_json(output / "manifest.json", manifest)
        try:
            store.put(f"runs/{manifest['run_id']}/manifest.json", (output / "manifest.json").read_bytes(), "application/json")
        except StoreUnavailable:
            pass  # Local current is the authoritative publication pointer.
        raise
