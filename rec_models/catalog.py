"""Published recommendation inputs; no raw files or pipeline imports."""
from collections import defaultdict
import json
import hashlib
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
from common.catalog import Catalog
from search_engine.retrieval import recent_key

CENTROID_LIMIT = 200
INDEX_FIELDS = ("category_l2", "category_l1", "color", "brand")


class RecCatalog(Catalog):
    def __init__(self, data, registry):
        super().__init__(data)
        if self.manifest.get('policy_version'):
            from common.catalog_policy import POLICY_VERSION
            if self.manifest['policy_version']!=POLICY_VERSION or hashlib.sha256(Path(registry).read_bytes()).hexdigest()!=self.manifest['persona_registry_sha256']:
                raise ValueError('catalog_registry_policy_mismatch')
        self.registry = {p["key"]: p for p in json.loads(Path(registry).read_text(encoding="utf-8"))["personas"]}
        folder = Path(data) / "index" / self.version
        scores = pq.read_table(folder / "item_persona_scores.parquet").to_pylist()
        self.persona_scores = {r["item_id"]: {k: r[k] for k in self.registry} for r in scores}
        if not set(self.items) <= self.persona_scores.keys():
            raise ValueError("persona_scores_missing")
        if any(not np.isfinite(v) or v < 0 for row in self.persona_scores.values() for v in row.values()):
            raise ValueError("invalid_persona_scores")
        self.neighbors = defaultdict(list)
        for r in pq.read_table(folder / "item_neighbors.parquet").to_pylist():
            if r["item_id"] not in self.positions or r["neighbor_id"] not in self.positions or r["item_id"] == r["neighbor_id"]:
                raise ValueError("invalid_neighbor_ids")
            self.neighbors[r["item_id"]].append(r)
        for rows in self.neighbors.values():
            rows.sort(key=lambda r: r["rank"])
        self.latest = sorted(self.items, key=lambda k: (-recent_key(self.items[k]), k))
        self.lookup = {field: defaultdict(list) for field in INDEX_FIELDS}
        for key in self.latest:
            for field in INDEX_FIELDS:
                self.lookup[field][self.items[key][field]].append(key)
        self.centroids = {}
        for persona in self.registry:
            ids = sorted(self.ids, key=lambda k: (-self.persona_scores[k][persona], k))[:CENTROID_LIMIT]
            if ids:
                self.centroids[persona] = self.matrix[[self.positions[k] for k in ids]].mean(axis=0)
        if self.manifest.get('policy_version'):
            stored=np.load(folder/'persona_centroids.npy',allow_pickle=False)
            if not np.array_equal(stored,np.stack(list(self.centroids.values()))):
                raise ValueError('persona_centroid_mismatch')
