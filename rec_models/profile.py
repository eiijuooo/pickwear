"""R1 pure normalization and explicitly supplied weight precedence."""
WEIGHT_NAMES = ("personalization", "price", "diversity", "freshness", "exploration")
DEFAULT_WEIGHT = 1.0


def prepare(request, registry):
    ratios = {k: v for k,v in request.persona_scores.items() if k in registry and v > 0}
    total = sum(ratios.values())
    ratios = {k: v/total for k,v in ratios.items()} if total else {}
    if not ratios and request.persona_hint in registry:
        ratios = {request.persona_hint: 1.0}
    cold = not (request.recent_clicks or request.session_interest or request.preferred_terms or request.avoid_terms)
    interest = dict(request.session_interest)
    blended = {}
    for p,r in ratios.items():
        for c,v in registry[p]["interest"].items():
            blended[c] = blended.get(c, 0) + r*v
    for c,v in blended.items():
        interest[c] = max(v, interest.get(c, 0))
    weights = {}
    for k in WEIGHT_NAMES:
        explicit = getattr(request, k + "_weight")
        weights[k] = explicit if explicit is not None else (
            sum(r*registry[p]["profile"].get(k, DEFAULT_WEIGHT) for p,r in ratios.items()) if ratios else DEFAULT_WEIGHT)
    return {"ratios": ratios, "interest": interest, "weights": weights, "cold": cold}


def persona_fit(catalog, ratios, keys=None):
    return {k: sum(r*catalog.persona_scores[k][p] for p,r in ratios.items()) for k in (catalog.items if keys is None else keys)}
