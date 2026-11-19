"""Validate exported image vectors without any external API or source writes."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import numpy as np

EMBEDDING_DIM = 768
MIN_NORM = 1e-12
NORM_TOLERANCE = 1e-5


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_vectors(ids, vectors, catalog_ids, dimension=EMBEDDING_DIM):
    if not isinstance(ids, list) or any(not isinstance(key, str) for key in ids):
        raise ValueError("vector_ids_must_be_string_list")
    if vectors.ndim != 2 or vectors.shape != (len(ids), dimension):
        raise ValueError("vector_shape_or_row_alignment_invalid")
    if not np.issubdtype(vectors.dtype, np.floating):
        raise ValueError("vector_dtype_not_float")
    duplicates = {key for key, count in Counter(ids).items() if count > 1}
    accepted_ids, accepted_rows, rejected = [], [], []
    for row, key in enumerate(ids):
        value = vectors[row].astype(np.float64)
        reasons = []
        if key in duplicates:
            reasons.append("duplicate_id")
        if key not in catalog_ids:
            reasons.append("id_not_in_catalog")
        if not np.isfinite(value).all():
            reasons.append("non_finite")
        norm = np.linalg.norm(value)
        if not np.isfinite(norm) or norm <= MIN_NORM:
            reasons.append("not_normalizable")
        if reasons:
            rejected.append({"source_row": row, "item_id": key, "reasons": reasons})
        else:
            accepted_ids.append(key)
            accepted_rows.append((value / norm).astype(np.float32))
    matrix = np.asarray(accepted_rows, dtype=np.float32).reshape(-1, dimension)
    return accepted_ids, matrix, {"input_rows": len(ids), "valid_rows": len(accepted_ids),
                                 "rejected_rows": rejected, "duplicate_ids": sorted(duplicates),
                                 "input_ids_sorted": ids == sorted(ids),
                                 "alignment": "Preserve original row i with ID i; filter both with same mask",
                                 "semantic_pairing": "exporter assertion; not independently reconstructable"}


def import_vectors(directory, catalog_ids):
    id_path, vector_path = directory / "item_ids.json", directory / "item_embeddings.npy"
    if not id_path.exists() or not vector_path.exists():
        return [], np.empty((0, EMBEDDING_DIM), dtype=np.float32), {
            "input_rows": 0, "valid_rows": 0, "rejected_rows": [], "warning": "export_files_missing"}
    ids = json.loads(id_path.read_text(encoding="utf-8-sig"))
    vectors = np.load(vector_path, mmap_mode="r", allow_pickle=False)
    valid_ids, matrix, report = validate_vectors(ids, vectors, catalog_ids)
    report.update(format="NPY", input_dtype=str(vectors.dtype), input_shape=list(vectors.shape),
                  id_sha256=sha256(id_path), vector_sha256=sha256(vector_path),
                  norm_tolerance=NORM_TOLERANCE, missing_catalog_ids=sorted(catalog_ids - set(valid_ids)))
    return valid_ids, matrix, report


def export_provenance(handoff, report):
    manifest_path = handoff / "export_manifest.json"
    if not manifest_path.exists():
        return {"available": False, "model_and_version_verified": False}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    hashes = manifest.get("hashes", {})
    return {"manifest_path": str(manifest_path), "manifest_sha256": sha256(manifest_path),
            "run": manifest.get("run"), "source": manifest.get("source"),
            "embedding": manifest.get("embedding"),
            "model_and_version_verified": manifest.get("source", {}).get("model_and_version_verified", False),
            "export_hash_match": {
                "ids": hashes.get("vectors/item_ids.json") == report.get("id_sha256"),
                "vectors": hashes.get("vectors/item_embeddings.npy") == report.get("vector_sha256")}}
