"""Immutable runtime snapshot. Only index/current and its version directory are read."""
import json
import os
from pathlib import Path
import re
import faiss
import numpy as np
import pyarrow.parquet as pq

VERSION_PATTERN = re.compile(r"v\d{8}-\d{4}\Z")
VECTOR_DIMENSION = 768
NORM_TOLERANCE = 1e-5
FAISS_THREADS = 2


class Catalog:
    def __init__(self, data):
        index_root = Path(data).resolve() / "index"
        version = (index_root / "current").read_text(encoding="utf-8").strip()
        if not VERSION_PATTERN.fullmatch(version):
            raise ValueError("invalid_catalog_version")
        folder = (index_root / version).resolve()
        if folder.parent != index_root.resolve():
            raise ValueError("catalog_outside_index")
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        isolated = (os.environ.get('CATALOG_RUNTIME') == 'isolated'
                    and manifest.get('scope') == 'isolated_eligibility_candidate'
                    and manifest.get('mode') == 'candidate' and manifest.get('published') is False)
        consistency = manifest.get('consistency', {})
        verified = consistency.get('isolated_structure_passed') if isolated else consistency.get('passed')
        if (manifest.get("catalog_version") != version
                or not (isolated or (manifest.get('published') and manifest.get('mode') == 'final'))
                or not verified):
            raise ValueError("catalog_not_verified_published_version")
        rows = pq.read_table(folder / "items.parquet").to_pylist()
        keys = [row["item_id"] for row in rows]
        if len(keys) != len(set(keys)) or any(not isinstance(key, str) for key in keys):
            raise ValueError("invalid_catalog_ids")
        self.items = {r["item_id"]: r for r in rows if r["curation_status"] in ("approved", "flagged")}
        self.ids = json.loads((folder / "item_ids.json").read_text(encoding="utf-8"))
        self.matrix = np.load(folder / "item_embeddings.npy", allow_pickle=False)
        self.index = faiss.deserialize_index(np.frombuffer((folder / "faiss.index").read_bytes(), dtype=np.uint8).copy())
        faiss.omp_set_num_threads(FAISS_THREADS)
        expected = {key for key, row in self.items.items() if row["has_embedding"]}
        if (len(self.ids) != len(set(self.ids)) or set(self.ids) != expected
                or self.matrix.shape != (len(self.ids), VECTOR_DIMENSION)
                or self.matrix.dtype != np.float32 or not np.isfinite(self.matrix).all()
                or self.index.ntotal != len(self.ids) or self.index.d != VECTOR_DIMENSION
                or not np.allclose(np.linalg.norm(self.matrix, axis=1), 1, atol=NORM_TOLERANCE)
                or not np.array_equal(self.index.reconstruct_n(0, self.index.ntotal), self.matrix)):
            raise ValueError("catalog_vector_alignment_failed")
        self.counts = {"all_items": len(rows), "service_items": len(self.items),
                       "index_items": len(self.ids), "service_without_embedding": len(self.items)-len(self.ids)}
        if (len(rows) != manifest["summary"]["source"]["rows"]
                or len(self.items) != manifest["summary"]["service"]["rows"]
                or len(self.ids) != manifest["index"]["index_size"]):
            raise ValueError("manifest_counts_mismatch")
        self.matrix.flags.writeable = False
        self.positions = {key: i for i,key in enumerate(self.ids)}
        self.version, self.manifest = version, manifest
        self.model_verified = manifest.get("embedding_provenance", {}).get("model_and_version_verified", False)
        from common.catalog_admission import load as load_admission
        load_admission(self, folder)
        from common.search_colors import load
        load(self)
        from common.product_presentation import load as load_presentation
        load_presentation(self)
