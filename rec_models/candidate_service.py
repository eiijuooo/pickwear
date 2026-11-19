"""SPEC 6.3 fourteen signals, bounded lookups, deterministic candidate selection."""
from collections import Counter
import hashlib
import math
import numpy as np
from search_engine.retrieval import vector_candidates

MIN_POOL = 75
POOL_MULTIPLIER = 1.5
LOOKUP_MULTIPLIER = 2
RECENT_LIMIT = 3
NEIGHBOR_LIMIT = 40
NEIGHBOR_WEIGHT = 8.0
ATTRIBUTE_WEIGHTS = {"category_l2": 3.0, "category_l1": 2.0, "color": 1.0, "brand": 1.5}
PREFERRED_WEIGHT = 7.0
AVOID_WEIGHT = -9.0
INTEREST_WEIGHTS = {"category_l2": 4.0, "category_l1": 2.0}
FIT_WEIGHT = 2.0
FIT_SOFT_WEIGHT = 1.0
GENDER_SOFT_WEIGHT = 3.0
FRESH_BOOST = 0.5
CLICK_DECAY = 0.8
VECTOR_FRACTION = 0.5
VECTOR_RANK_WEIGHT = 2.0
VECTOR_SIM_WEIGHT = 0.01
COVERAGE_LIMIT = 500
CATEGORY_CAP = 20
COVERAGE_FLOOR = 0.01
COVERAGE_WEIGHT = 0.2
SEED_HEX_LENGTH = 16
VECTOR_FETCH_GROWTH = 2
FLAGS = ("matches_recent_click_signal", "matches_session_interest", "matches_query_intent", "matches_query_avoid")
REASONS = {"similar_to_recent":60, "query_intent_match":70, "embedding_candidate":20,
           "coverage_exploration":10, "cold_start_persona":5}


def eligible(catalog, request, modes):
    clicked = set(request.recent_clicks)
    return {k for k,r in catalog.items.items() if k not in clicked
            and r["curation_status"] in ("approved", "flagged")
            and (modes["GENDER"] != "filter" or request.target_audience == "all"
                 or r["gender"] in (request.target_audience, "unisex"))}


def coverage_ids(catalog, pool, user_id, limit):
    pool = sorted(pool)
    if not pool:
        return []
    seed = int(hashlib.sha256(user_id.encode()).hexdigest()[:SEED_HEX_LENGTH], 16)
    offset = seed % len(pool)
    step = seed % (len(pool)-1)+1 if len(pool) > 1 else 1
    while math.gcd(step, len(pool)) != 1:
        step += 1
    counts, result = Counter(), []
    for i in range(len(pool)):
        key = pool[(offset+i*step) % len(pool)]
        category = catalog.items[key]["category_l2"]
        if counts[category] < CATEGORY_CAP:
            result.append(key)
            counts[category] += 1
        if len(result) >= limit:
            break
    return result


def user_vector(catalog, request, ratios):
    vectors = [(catalog.matrix[catalog.positions[k]], CLICK_DECAY**i)
               for i,k in enumerate(request.recent_clicks) if k in catalog.positions]
    if vectors:
        value = sum(v*w for v,w in vectors) / sum(w for _,w in vectors)
    elif ratios and catalog.centroids:
        value = sum(r*catalog.centroids[p] for p,r in ratios.items() if p in catalog.centroids)
    else:
        return None
    norm = np.linalg.norm(value)
    return np.asarray(value / norm, dtype=np.float32) if norm > 0 else None


def fresh(item):
    return FRESH_BOOST if item["is_new_item"] else 0.0


def eligible_vector_neighbors(catalog, vector, allowed, count):
    """Exact top eligible rows, expanding only when filtering removes enough hits."""
    fetch = min(len(catalog.ids),count)
    while fetch:
        found = [r for r in vector_candidates(catalog,vector,fetch) if r["item_id"] in allowed]
        if len(found) >= count or fetch == len(catalog.ids):
            return found[:count]
        fetch = min(len(catalog.ids),fetch*VECTOR_FETCH_GROWTH)
    return []


def base_row(key, fit):
    return {"item_id":key, "candidate_score":0.0, "candidate_reason":"ranking_score",
            "persona_fit":fit, "candidate_components":{}, "signals":[], **{k:False for k in FLAGS}}


def generate(catalog, request, profile, fits, modes):
    size = max(MIN_POOL, int(request.top_n*POOL_MULTIPLIER))
    limit = LOOKUP_MULTIPLIER*size
    allowed = eligible(catalog, request, modes)
    pool = {}
    def add(key, signal, amount, flag=None, reason=None):
        if key not in allowed:
            return
        row = pool.setdefault(key, base_row(key, fits[key]))
        row["candidate_score"] += amount
        row["candidate_components"][signal] = row["candidate_components"].get(signal,0) + amount
        if signal not in row["signals"]:
            row["signals"].append(signal)
        if flag:
            row[flag] = True
        if reason and REASONS.get(reason,0) > REASONS.get(row["candidate_reason"],0):
            row["candidate_reason"] = reason
    def lookup(field, value):
        return [k for k in catalog.lookup[field].get(value, []) if k in allowed][:limit]
    if profile["cold"]:
        keys = sorted(allowed, key=lambda k:(-fits[k], k)) if profile["ratios"] else [k for k in catalog.latest if k in allowed]
        for key in keys[:size]:
            add(key,"cold_start",fits[key]+fresh(catalog.items[key]),reason="cold_start_persona")
    else:
        for clicked in request.recent_clicks[:RECENT_LIMIT]:
            for neighbor in catalog.neighbors.get(clicked, [])[:NEIGHBOR_LIMIT]:
                add(neighbor["neighbor_id"],"neighbors", NEIGHBOR_WEIGHT*neighbor["similarity"],reason="similar_to_recent")
        for clicked in request.recent_clicks:
            if clicked not in catalog.items:
                continue
            source = catalog.items[clicked]
            for field,weight in ATTRIBUTE_WEIGHTS.items():
                if field == "color" and (modes["COLOR_MAIN"] == "off" or "color_mismatch" in source["curation_reasons"]):
                    continue
                for key in lookup(field,source[field]):
                    if field == "color" and "color_mismatch" in catalog.items[key]["curation_reasons"]:
                        continue
                    add(key,field,weight,"matches_recent_click_signal")
        for key in sorted(allowed) if request.preferred_terms or request.avoid_terms else ():
            text = catalog.items[key]["search_text"]
            positive = sum(t.casefold() in text for t in request.preferred_terms if t.strip())
            negative = sum(t.casefold() in text for t in request.avoid_terms if t.strip())
            if positive:
                add(key,"preferred",PREFERRED_WEIGHT*positive,"matches_query_intent","query_intent_match")
            if negative:
                add(key,"avoid",AVOID_WEIGHT*negative,"matches_query_avoid")
        for category,value in profile["interest"].items():
            for field,weight in INTEREST_WEIGHTS.items():
                for key in lookup(field,category):
                    add(key,"interest_"+field,weight*value,"matches_session_interest")
        if request.preferred_fit and modes["FIT"] != "off":
            for key in sorted(allowed):
                if catalog.items[key]["fit"] == request.preferred_fit:
                    add(key,"fit",FIT_SOFT_WEIGHT if modes["FIT"] == "soft" else FIT_WEIGHT)
        for key in list(pool):
            add(key,"fresh",fresh(catalog.items[key]))
        if len(pool) < size:
            for key in sorted(allowed-pool.keys(), key=lambda k:(-fits[k],k))[:size-len(pool)]:
                add(key,"fill",fits[key]+fresh(catalog.items[key]),reason="cold_start_persona")
        vector = user_vector(catalog,request,profile["ratios"])
        if vector is not None:
            found = eligible_vector_neighbors(catalog,vector,allowed,int(size*VECTOR_FRACTION))
            for rank,row in enumerate(found):
                key = row["item_id"]
                if key not in pool:
                    add(key,"fresh",fresh(catalog.items[key]))
                add(key,"embedding",VECTOR_RANK_WEIGHT/(rank+1)+VECTOR_SIM_WEIGHT*max(row["vector_score"],0),reason="embedding_candidate")
        for rank,key in enumerate(coverage_ids(catalog,allowed,request.user_id,min(COVERAGE_LIMIT,size)),1):
            if key not in pool:
                add(key,"fresh",fresh(catalog.items[key]))
            add(key,"coverage",max(COVERAGE_FLOOR,COVERAGE_WEIGHT/rank),reason="coverage_exploration")
    if modes["GENDER"] == "soft" and request.target_audience != "all":
        for key in pool:
            if catalog.items[key]["gender"] in (request.target_audience,"unisex"):
                add(key,"gender",GENDER_SOFT_WEIGHT)
    def priority(row):
        signals = row["signals"]
        group = (0 if row["matches_query_intent"] and row["candidate_score"] > 0 else
                 1 if "neighbors" in signals else 2 if "embedding" in signals else 3 if "coverage" in signals else 4)
        return group, -row["candidate_score"], row["item_id"]
    rows = list(pool.values())
    # Cold-start selection already used persona-fit/date ordering; do not replace it with coverage priority.
    return rows if profile["cold"] else sorted(rows,key=priority)[:size]
