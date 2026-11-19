"""Registry-driven SPEC 8.3 rules; no persona keys or counts in processing code."""
from collections import Counter, defaultdict
import json
import numpy as np


def load_registry(path):
    registry = json.loads(path.read_text(encoding="utf-8"))
    keys = [persona["key"] for persona in registry["personas"]]
    if not keys or len(set(keys)) != len(keys) or registry["score_smoothing"] <= 0:
        raise ValueError("invalid_persona_registry")
    return registry


def rule_matches(rule, item, thresholds):
    value = item.get(rule.get("field"))
    operation = rule["op"]
    if operation == "truthy":
        return bool(value)
    if operation == "in":
        return value in rule["values"]
    if operation == "length_at_least":
        return len(value or []) >= rule["value"]
    if operation == "at_least":
        return value is not None and value >= rule["value"]
    if operation == "contains_any":
        return any(term.casefold() in (value or "").casefold() for term in rule["values"])
    if operation == "intersects":
        return bool(set(value or []).intersection(rule["values"]))
    if operation == "price_percentile":
        bound = rule["bound"]
        threshold = thresholds[(item["category_l2"], bound)]
        return item["price"] <= threshold if bound == "low" else item["price"] >= threshold
    raise ValueError("unknown_persona_rule:" + operation)


def score_items(items, registry):
    prices = defaultdict(list)
    for item in items:
        prices[item["category_l2"]].append(item["price"])
    percentiles = registry["price_percentiles"]
    thresholds = {(category, bound): float(np.quantile(values, percentiles[bound], method=percentiles["method"]))
                  for category, values in prices.items() for bound in ("low", "high")}
    scores, counts = [], Counter()
    for item in items:
        raw = {}
        for persona in registry["personas"]:
            hits = []
            for rule in persona["rules"]:
                match = rule_matches(rule, item, thresholds)
                hits.append(match)
                counts[persona["key"] + ":" + rule["id"]] += int(match)
            raw[persona["key"]] = sum(hits) * registry["rule_increment"] + registry["score_smoothing"]
        total = sum(raw.values())
        scores.append({"item_id": item["item_id"], **{key: value / total for key, value in raw.items()}})
    return scores, {"rule_hits": dict(counts), "price_thresholds": [
        {"category_l2": cat, "bound": bound, "price": value} for (cat, bound), value in thresholds.items()]}
