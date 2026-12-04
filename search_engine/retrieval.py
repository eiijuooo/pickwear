"""Q5 exact cosine retrieval and SPEC keyword candidate scoring."""
import re
import numpy as np
from common.catalog import VECTOR_DIMENSION
from common.search_colors import colors

CANDIDATE_LIMIT = 150
KEYWORD_MERGE_LIMIT = 50
KEYWORD_CATEGORY_WEIGHT = 2.0
KEYWORD_COLOR_WEIGHT = 1.5
KEYWORD_TOKEN_WEIGHT = 1.0
FIELD_MODE = {"colors": "COLOR_MAIN", "categories_l2": "SUB_CATEGORY", "category_l1": "CATEGORY",
              "gender": "GENDER", "fit": "FIT", "season": "SEASON"}


def category_match(item, parsed, modes):
    if parsed["categories_l2"] and modes["SUB_CATEGORY"] != "off":
        return ("l2_unmapped" not in item["curation_reasons"]
                and item["category_l2"] in parsed["categories_l2"])
    return bool(parsed["category_l1"] and modes["CATEGORY"] != "off"
                and item["category_l1"] == parsed["category_l1"])


def color_match(item, parsed, modes):
    return bool(modes["COLOR_MAIN"] != "off" and "color_mismatch" not in item["curation_reasons"]
                and bool(colors(item) & set(parsed["colors"])))


def query_tokens(parsed, spans, modes, item):
    chars = list(parsed["raw"].casefold())
    for start, end, field in spans:
        ignored = (field in ("price", "stop", "color_scope") or modes.get(FIELD_MODE.get(field)) == "off"
                   or field == "colors" and "color_mismatch" in item["curation_reasons"])
        if ignored:
            chars[start:end] = " " * (end-start)
    return set(re.findall(r"[\w가-힣]+", "".join(chars)))


def keyword_score(item, parsed, spans, modes, tokens=None):
    return (KEYWORD_CATEGORY_WEIGHT * category_match(item, parsed, modes)
            + KEYWORD_COLOR_WEIGHT * color_match(item, parsed, modes)
            + KEYWORD_TOKEN_WEIGHT * sum(token in item["search_text"] for token in (query_tokens(parsed, spans, modes, item) if tokens is None else tokens)))


def recent_key(item):
    # Compatibility helper: collection dates have no ordering meaning.
    return 0


def keyword_candidates(catalog, parsed, spans, modes, limit=CANDIDATE_LIMIT):
    # query_tokens depends on each item's color_mismatch flag only. Compute each
    # variant once per request; every service item is still scored and sorted.
    variants={}
    candidates=[]
    for key,item in catalog.items.items():
        variant='color_mismatch' in item['curation_reasons']
        if variant not in variants:variants[variant]=query_tokens(parsed,spans,modes,item)
        candidates.append({'item_id':key,'vector_score':0.0,'keyword_score':keyword_score(item,parsed,spans,modes,variants[variant])})
    candidates.sort(key=lambda c: (-c["keyword_score"], -recent_key(catalog.items[c["item_id"]]), c["item_id"]))
    return candidates[:limit]


def normalize_query(vector):
    matrix = np.asarray(vector, dtype=np.float32)
    if matrix.shape != (VECTOR_DIMENSION,) or not np.isfinite(matrix).all():
        raise ValueError("invalid_query_embedding")
    norm = np.linalg.norm(matrix)
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("invalid_query_embedding_norm")
    return np.ascontiguousarray(matrix / norm)


def vector_candidates(catalog, vector, limit=CANDIDATE_LIMIT):
    if not catalog.ids:
        return []
    query = normalize_query(vector)
    scores, positions = catalog.index.search(query.reshape(1, -1), min(limit, len(catalog.ids)))
    return [{"item_id": catalog.ids[int(pos)], "vector_score": float(score), "keyword_score": 0.0}
            for score,pos in zip(scores[0], positions[0]) if pos >= 0]


def merge_candidates(vector, keyword):
    merged = {row["item_id"]: dict(row) for row in vector}
    for row in keyword:
        if row["item_id"] in merged:
            merged[row["item_id"]]["keyword_score"] = row["keyword_score"]
        else:
            merged[row["item_id"]] = dict(row)
    return list(merged.values())


def cross_similarity(catalog, ids):
    unique = list(dict.fromkeys(ids))
    valid = [key for key in unique if key in catalog.positions]
    missing = {key: "embedding_missing" if key in catalog.items else "unknown_or_rejected_id"
               for key in unique if key not in catalog.positions}
    matrix = catalog.matrix[[catalog.positions[key] for key in valid]]
    scores = matrix @ matrix.T
    return {"similarities": {key: {other: float(scores[i,j]) for j,other in enumerate(valid)}
                              for i,key in enumerate(valid)}, "unavailable": missing}
