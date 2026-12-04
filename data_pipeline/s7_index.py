"""Exact cosine FAISS index and per-item top-40 neighbors."""
import json
import faiss
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

NEIGHBOR_COUNT = 40
SEARCH_BATCH_SIZE = 256
FAISS_THREADS = 2
NEIGHBOR_SCHEMA = pa.schema([("item_id", pa.string()), ("neighbor_id", pa.string()),
                             ("similarity", pa.float32()), ("rank", pa.int32())])


def build_index(items, vector_ids, vectors, output, neighbor_count=NEIGHBOR_COUNT):
    service_ids = {item["item_id"] for item in items if item["curation_status"] in ("approved", "flagged")}
    rows = [row for row, key in enumerate(vector_ids) if key in service_ids]
    ids = [vector_ids[row] for row in rows]
    matrix = np.ascontiguousarray(vectors[rows], dtype=np.float32)
    faiss.omp_set_num_threads(FAISS_THREADS)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(matrix)
    output.mkdir(parents=True, exist_ok=True)
    np.save(output / "item_embeddings.npy", matrix, allow_pickle=False)
    (output / "item_ids.json").write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")
    # Python handles Unicode Windows paths; the native FAISS file API may not.
    (output / "faiss.index").write_bytes(faiss.serialize_index(index).tobytes())
    neighbors = []
    k = min(neighbor_count + 1, len(ids))
    for start in range(0, len(ids), SEARCH_BATCH_SIZE):
        scores, positions = index.search(matrix[start:start+SEARCH_BATCH_SIZE], k)
        for offset, (values, indices) in enumerate(zip(scores, positions)):
            row = start + offset
            candidates = [(float(score), ids[int(pos)]) for score, pos in zip(values, indices)
                          if pos >= 0 and pos != row]
            candidates.sort(key=lambda pair: (-pair[0], pair[1]))
            for rank, (score, key) in enumerate(candidates[:neighbor_count], start=1):
                neighbors.append({"item_id": ids[row], "neighbor_id": key, "similarity": score, "rank": rank})
    pq.write_table(pa.Table.from_pylist(neighbors, schema=NEIGHBOR_SCHEMA), output / "item_neighbors.parquet")
    return {"index_size": index.ntotal, "neighbor_rows": len(neighbors),
            "neighbors_per_item": min(neighbor_count, max(0, len(ids)-1)),
            "excluded_valid_vectors": len(vector_ids)-len(ids),
            "row_alignment": "IDs, NPY matrix and FAISS added in identical filtered input order",
            "metric": "cosine (normalized float32 / IndexFlatIP)"}
