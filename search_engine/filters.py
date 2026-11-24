"""Q6: exactly the SPEC filters, relaxation order, and weights."""
from search_engine.retrieval import category_match, color_match, recent_key
from search_engine.condition_summary import condition_summary

CATEGORY_BONUS = 0.15
COLOR_BONUS = 0.10
FIT_BONUS = 0.05
SEASON_BONUS = 0.05


def rank_candidates(candidates, catalog, parsed, modes, top_k, search_mode, target_audience=None):
    gender = parsed["gender"] or target_audience
    use_season = bool(parsed["season"] and modes["SEASON"] == "filter")
    use_gender = bool(gender and modes["GENDER"] == "filter")

    def select(season_filter, gender_filter):
        kept = []
        for candidate in candidates:
            item = catalog.items[candidate["item_id"]]
            if item["curation_status"] == "rejected":
                continue
            if parsed["price_min"] is not None and item["price"] < parsed["price_min"]:
                continue
            if parsed["price_max"] is not None and item["price"] > parsed["price_max"]:
                continue
            if season_filter and not set(item["season"]) & set(parsed["season"]):
                continue
            if gender_filter and item["gender"] not in (gender, "unisex"):
                continue
            kept.append(candidate)
        return kept

    selected = select(use_season, use_gender)
    relaxed = []
    if len(selected) < top_k and use_season:
        use_season = False
        relaxed.append("season")
        selected = select(use_season, use_gender)
    if len(selected) < top_k and use_gender:
        use_gender = False
        relaxed.append("gender")
        selected = select(use_season, use_gender)
    kind_mode = modes["SUB_CATEGORY"] if parsed["categories_l2"] and modes["SUB_CATEGORY"] != "off" else modes["CATEGORY"]
    joint_enabled = (bool(parsed["categories_l2"] or parsed["category_l1"]) and bool(parsed["colors"])
                     and kind_mode == "filter" and modes["COLOR_MAIN"] == "filter")
    matched = [row for row in selected if category_match(catalog.items[row["item_id"]], parsed, modes)
               and color_match(catalog.items[row["item_id"]], parsed, modes)]
    joint_applied = joint_enabled and len(matched) >= top_k
    if joint_applied:
        selected = matched
    scored = []
    for row in selected:
        item = catalog.items[row["item_id"]]
        bonuses = {"category": CATEGORY_BONUS * category_match(item, parsed, modes),
                   "color": COLOR_BONUS * color_match(item, parsed, modes),
                   "fit": FIT_BONUS * bool(modes["FIT"] != "off" and parsed["fit"] and item["fit"] == parsed["fit"]),
                   "season": SEASON_BONUS * bool(modes["SEASON"] == "soft" and parsed["season"]
                                                 and set(item["season"]) & set(parsed["season"]))}
        base = row["keyword_score"] if search_mode == "keyword" else row["vector_score"]
        scored.append({**row, "score": base + sum(bonuses.values()), "score_components": {"base": base, **bonuses}})
    scored.sort(key=lambda row: (-row["score"], -recent_key(catalog.items[row["item_id"]]), row["item_id"]))
    return scored[:top_k], {"relaxed": relaxed, "eligible": len(scored), "joint_filter_applied": joint_applied,
                           "audience_source": "rule" if parsed["gender"] else "request" if target_audience else "absent",
                           "conditions": condition_summary(parsed, modes, gender, use_gender, use_season, joint_applied)}
