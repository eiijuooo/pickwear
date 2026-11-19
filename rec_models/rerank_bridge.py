"""R4 near-score ordering and R5 deterministic exploration; never expands candidates."""
from collections import Counter
import hashlib
import json
import random
from rec_models.ranking_service import minmax
from rec_models.bandit_store import ucb_values

POOL_FACTOR = 3
NEAR_THRESHOLD = 0.01
DIVERSITY_PENALTY = 0.003
PRICE_PENALTY = 0.002
FRESH_BONUS = 0.002
DEFAULT_EXPLORATION_RATIO = 0.6
MAX_SLOTS = 30
MIN_EXPLORE_TOP_N = 3
SCORE_WEIGHT = 0.25
CATEGORY_WEIGHT = 0.20
PRICE_WEIGHT = 0.20
COVERAGE_WEIGHT = 2.00
UCB_WEIGHT = 0.60
FRESH_WEIGHT = 0.30
RANDOM_WEIGHT = 0.20
MAX_CATEGORY_RUN = 2
SINGLE_SLOT_DIVISOR = 3
SEED_CLICKS = 5


def exploration_slots(top_n, weight, ratio=DEFAULT_EXPLORATION_RATIO):
    if top_n < MIN_EXPLORE_TOP_N or weight == 0:
        return 0
    return min(max(1,round(top_n*ratio*weight)),MAX_SLOTS,top_n-1)


def diversity_guard(rows, catalog, limit):
    remaining, result = list(rows), []
    while remaining and len(result) < limit:
        chosen = 0
        if len(result) >= MAX_CATEGORY_RUN:
            categories = [catalog.items[r["item_id"]]["category_l2"] for r in result[-MAX_CATEGORY_RUN:]]
            if len(set(categories)) == 1:
                chosen = next((i for i,r in enumerate(remaining) if catalog.items[r["item_id"]]["category_l2"] != categories[0]),0)
        result.append(remaining.pop(chosen))
    return result


def rerank(rows, catalog, top_n, weights, slots):
    ordered = sorted(rows,key=lambda r:(-r["raw_score"],r["item_id"]))
    pool = ordered[:POOL_FACTOR*top_n]
    prices = minmax([catalog.items[r["item_id"]]["price"] for r in pool])
    counts = Counter()
    result = []
    for row,price in zip(pool,prices):
        item = catalog.items[row["item_id"]]
        rank = counts[item["category_l2"]]
        counts[item["category_l2"]] += 1
        parts = {"base":row["raw_score"], "diversity":-rank*DIVERSITY_PENALTY*weights["diversity"],
                 "price":-price*PRICE_PENALTY*max(weights["price"]-1,0),
                 "freshness":FRESH_BONUS*weights["freshness"]*bool(item["is_new_item"])}
        reason = "new_item_boost" if item["is_new_item"] and row["reason"] == "ranking_score" else row["reason"]
        result.append({**row,"soft_score":sum(parts.values()),"rerank_components":parts,"reason":reason})
    if result:
        boundary = result[0]["raw_score"]-NEAR_THRESHOLD
        near = [r for r in result if r["raw_score"] >= boundary]
        rest = [r for r in result if r["raw_score"] < boundary]
        result = sorted(near,key=lambda r:(-r["soft_score"],r["item_id"]))+rest
    main = diversity_guard(result,catalog,max(0,top_n-slots))
    return main, {r["item_id"]:r for r in result}


def seed_for(request, profile):
    # Canonical serialization makes dictionary insertion order irrelevant.
    parts = [request.user_id, request.recent_clicks[:SEED_CLICKS], profile["interest"],
             {"preferred":request.preferred_terms,"avoid":request.avoid_terms}]
    return int(hashlib.sha256(json.dumps(parts,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest(),16)


def explore(rows, main, enriched, catalog, request, profile, snapshot, slots):
    weights = profile["weights"]
    chosen = {r["item_id"] for r in main}
    remaining = [enriched.get(r["item_id"],r) for r in rows if r["item_id"] not in chosen]
    # R5 normalization is over exploration candidates, after removing main results.
    ucb = ucb_values(snapshot,[r["item_id"] for r in rows])
    scores = minmax([r["raw_score"] for r in remaining])
    prices = minmax([catalog.items[r["item_id"]]["price"] for r in remaining])
    norms = minmax([ucb[r["item_id"]] for r in remaining])
    counts = Counter(catalog.items[r["item_id"]]["category_l2"] for r in main)
    rng = random.Random(seed_for(request,profile))
    candidates = []
    for row,score,price,norm in zip(remaining,scores,prices,norms):
        item = catalog.items[row["item_id"]]
        coverage = row["candidate_reason"] == "coverage_exploration"
        parts = {"score":SCORE_WEIGHT*score,"diversity":-CATEGORY_WEIGHT*weights["diversity"]*counts[item["category_l2"]],
                 "price":-PRICE_WEIGHT*max(weights["price"]-1,0)*price,"coverage":COVERAGE_WEIGHT*weights["exploration"]*coverage,
                 "ucb":UCB_WEIGHT*weights["exploration"]*norm,"freshness":FRESH_WEIGHT*weights["freshness"]*bool(item["is_new_item"]),
                 "random":RANDOM_WEIGHT*weights["exploration"]*rng.random()}
        reason = "bandit_reward_exploration" if ucb[row["item_id"]] > 0 else "mab_exploration"
        if item["is_new_item"] and not coverage:
            reason = "new_item_boost"
        candidates.append({**row,"is_exploration":True,"reason":reason,"exploration_score":sum(parts.values()),
                           "exploration_components":parts,"ucb":ucb[row["item_id"]]})
    selected = sorted(candidates,key=lambda r:(-r["exploration_score"],r["item_id"]))[:slots]
    result = list(main)
    occupied = set()
    for i,row in enumerate(selected,1):
        pos = max(request.top_n//SINGLE_SLOT_DIVISOR,1) if len(selected)==1 else max(1,round(request.top_n/(len(selected)+1)*i))
        while pos in occupied:
            pos += 1
        pos = min(pos,len(result))
        occupied.add(pos)
        result.insert(pos,row)
    result = diversity_guard(result,catalog,request.top_n)
    maximum = max((r["raw_score"] for r in result),default=0)
    for i,row in enumerate(result,1):
        row["rank"] = i
        row["score"] = row["raw_score"]/maximum if maximum != 0 else 0.0
    return result
