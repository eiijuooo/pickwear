"""Pure R3 ranking with explicit formula components."""
import math

CANDIDATE_SHARE = 0.6
PERSONA_SHARE = 0.4
PREFERRED_BONUS = 0.08
AVOID_PENALTY = 0.12


def minmax(values):
    if not values:
        return []
    low, high = min(values), max(values)
    if high == low:
        return [0.0]*len(values)
    return [(v-low)/(high-low) for v in values]


def rank(rows, catalog, request, profile):
    candidates = minmax([r["candidate_score"] for r in rows])
    personas = minmax([r["persona_fit"] for r in rows]) if profile["ratios"] else [0.0]*len(rows)
    result, fallback = [], False
    weight = profile["weights"]["personalization"]
    for row,cn,pn in zip(rows,candidates,personas):
        text = catalog.items[row["item_id"]]["search_text"]
        positive = sum(t.casefold() in text for t in request.preferred_terms if t.strip())
        negative = sum(t.casefold() in text for t in request.avoid_terms if t.strip())
        try:
            base = (CANDIDATE_SHARE*cn + PERSONA_SHARE*weight*pn)/(CANDIDATE_SHARE+PERSONA_SHARE*weight)
            score = base + PREFERRED_BONUS*positive - AVOID_PENALTY*negative
            if not math.isfinite(score):
                raise ArithmeticError("nonfinite_rank")
            parts = {"candidate_norm":cn,"persona_norm":pn,"weighted_base":base,
                     "preferred_bonus":PREFERRED_BONUS*positive,"avoid_penalty":-AVOID_PENALTY*negative}
        except ArithmeticError:
            score, parts, fallback = cn, {"candidate_norm":cn,"fallback":True}, True
        reason = ("query_intent_match" if row["matches_query_intent"] else
                  "cold_start_persona" if row["candidate_reason"] == "cold_start_persona" else
                  "session_interest_match" if row["matches_session_interest"] else
                  "recent_click_similarity" if row["matches_recent_click_signal"] or "neighbors" in row["signals"] else "ranking_score")
        result.append({**row,"raw_score":score,"reason":reason,"score_components":parts,"is_exploration":False})
    return sorted(result,key=lambda r:(-r["raw_score"],r["item_id"])), fallback
