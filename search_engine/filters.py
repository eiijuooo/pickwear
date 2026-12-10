"""Q6: exactly the SPEC filters, relaxation order, and weights."""
from search_engine.retrieval import category_match, color_match, recent_key
from search_engine.condition_summary import condition_summary
from common.search_colors import colors, conditions as color_conditions
from common.catalog_stages import allowed
from search_engine.photo_color import contribution
from search_engine import photo_attributes

CATEGORY_BONUS = 0.15
COLOR_BONUS = 0.10
FIT_BONUS = 0.05
SEASON_BONUS = 0.05


def rank_candidates(candidates, catalog, parsed, modes, top_k, search_mode, target_audience=None, strict_conditions=False,
                    photo_context=None, photo_config=None):
    # New explicit exclusions must never trigger the legacy scarcity relaxation.
    strict_conditions = strict_conditions or bool(parsed.get('excluded_colors'))
    gender = parsed["gender"] or target_audience
    use_season = bool(parsed["season"] and modes["SEASON"] == "filter")
    use_gender = bool(gender and (modes["GENDER"] == "filter" or strict_conditions))

    def select(season_filter, gender_filter):
        kept = []
        if parsed.get('condition_conflicts'):
            return kept
        for candidate in candidates:
            item = catalog.items[candidate["item_id"]]
            if not allowed(item, 'search'):
                continue
            if parsed.get('excluded_colors') and (colors(item) & set(parsed['excluded_colors'])
                    or not item.get('color') or 'color_mismatch' in item['curation_reasons']):
                continue
            if item["curation_status"] == "rejected":
                continue
            if photo_context and photo_context.get('category_filter_applied') and item['category_l2']!=photo_context['category']['value']:
                continue
            if not photo_attributes.category_allowed(item,photo_context):
                continue
            if parsed["price_min"] is not None and item["price"] < parsed["price_min"]:
                continue
            if parsed["price_max"] is not None and item["price"] > parsed["price_max"]:
                continue
            if season_filter and not set(item["season"]) & set(parsed["season"]):
                continue
            if gender_filter and item["gender"] not in (gender, "unisex"):
                continue
            if strict_conditions:
                if (parsed['category_l1'] or parsed['categories_l2']) and not category_match(item,parsed,modes):continue
                if parsed['colors'] and not color_match(item,parsed,modes):continue
                if parsed['fit'] and item.get('fit')!=parsed['fit']:continue
            kept.append(candidate)
        return kept

    selected = select(use_season, use_gender)
    relaxed = []
    if not strict_conditions and len(selected) < top_k and use_season:
        use_season = False
        relaxed.append("season")
        selected = select(use_season, use_gender)
    if not strict_conditions and len(selected) < top_k and use_gender:
        use_gender = False
        relaxed.append("gender")
        selected = select(use_season, use_gender)
    kind_mode = modes["SUB_CATEGORY"] if parsed["categories_l2"] and modes["SUB_CATEGORY"] != "off" else modes["CATEGORY"]
    joint_enabled = (bool(parsed["categories_l2"] or parsed["category_l1"]) and bool(parsed["colors"])
                     and kind_mode == "filter" and modes["COLOR_MAIN"] == "filter")
    matched = [row for row in selected if category_match(catalog.items[row["item_id"]], parsed, modes)
               and color_match(catalog.items[row["item_id"]], parsed, modes)]
    joint_applied = strict_conditions or joint_enabled and len(matched) >= top_k
    if joint_applied and not strict_conditions:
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
        if photo_context and photo_context.get('semantic'):
            photo_bonus, neck_bonus, photo_evidence=photo_attributes.contribution(item,photo_context,photo_config)
            bonuses['photo_neckline']=neck_bonus
        else:photo_bonus, photo_evidence = contribution(item, photo_context, photo_config)
        if photo_context:
            bonuses['photo_color'] = photo_bonus
        scored.append({**row, "score": base + sum(bonuses.values()), "score_components": {"base": base, **bonuses},
                       **({'photo_color_evidence': photo_evidence} if photo_context else {})})
    scored.sort(key=lambda row: (-row["score"], -recent_key(catalog.items[row["item_id"]]), row["item_id"]))
    photo_details = {}
    if photo_context:
        matched = sum(row['score_components']['photo_color'] > 0 for row in scored)
        photo_details = {'photo_conditions': {**photo_context, 'applied': bool(matched),
                         'matched_candidates': matched, 'eligible_candidates': len(scored),
                         'returned_matches': sum(row['score_components']['photo_color'] > 0 for row in scored[:top_k]),
                         'bonus': photo_config['semantic']['exact_color_bonus'] if photo_context.get('semantic') else photo_config['bonus'],
                         **({'scoring_policy':photo_config['semantic']} if photo_context.get('semantic') else {}),
                         'photo_category_rejected':sum(not photo_attributes.category_allowed(catalog.items[r['item_id']],photo_context) for r in candidates),
                         'ranking_status': ('applied' if matched else 'no_matching_candidate')
                            if photo_context['ranking_status'] == 'ready' else photo_context['ranking_status']}}
    return scored[:top_k], {"relaxed": relaxed, "eligible": len(scored), "joint_filter_applied": joint_applied,
                           **photo_details,
                           "audience_source": "rule" if parsed["gender"] else "request" if target_audience else "absent",
                           "conditions": {**condition_summary(parsed, modes, gender, use_gender, use_season, joint_applied, strict_conditions),
                                          **color_conditions(catalog, parsed, candidates)}}
