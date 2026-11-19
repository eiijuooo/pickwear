"""Pure SPEC 4.4 checks. Keep every reason and the most severe status."""
from common.query_terms import COLOR_QUERY_TERMS, PRODUCT_QUERY_TERMS, matched_values

SEVERITY = {"approved": 0, "flagged": 1, "rejected": 2}
ALLOWED_CATEGORIES = {"top", "pants", "outer"}
ALLOWED_GENDERS = {"men", "women", "unisex"}
ALLOWED_FITS = {"regular", "over", "slim"}
LENGTH_CONFLICTS = {"retained_current_conflict", "conflicting_source"}


def image_check(item, asset, provenance, development):
    if asset["status"] in ("not_found", "invalid"):
        return "rejected", "no_image"
    if asset["status"] == "pending":
        return ("flagged", "image_pending") if development else ("rejected", "no_image")
    if asset["status"] != "ok":
        raise ValueError("unknown_asset_status")


def attribute_check(item, *_):
    if (item["category_l1"] not in ALLOWED_CATEGORIES or item["gender"] not in ALLOWED_GENDERS
            or item["color"] not in COLOR_QUERY_TERMS or item["fit"] not in ALLOWED_FITS
            or item["price"] is None or item["price"] <= 0):
        return "rejected", "invalid_attribute"


def color_check(item, *_):
    colors = matched_values(item["name"], COLOR_QUERY_TERMS)
    actual = {item["color"], *(item.get("color_sub") or "").split(";")}
    if colors and not colors.intersection(actual):
        return "flagged", "color_mismatch"


def category_check(item, *_):
    categories = matched_values(item["name"], PRODUCT_QUERY_TERMS)
    if categories and item["category_l1"] not in categories:
        return "flagged", "category_mismatch"


def length_check(item, asset, provenance, development):
    if any(row["attribute"] == "length" and row["status"] in LENGTH_CONFLICTS for row in provenance):
        return "flagged", "length_conflict"


def mapping_check(item, *_):
    if item["category_l2"] == "상의 기타":
        return "flagged", "l2_unmapped"


def bundle_check(item, *_):
    if item["is_bundle"]:
        return "flagged", "bundle"


CHECKS = (image_check, attribute_check, color_check, category_check, length_check, mapping_check, bundle_check)


def curate(item, asset, provenance=(), development=False):
    results = [result for check in CHECKS if (result := check(item, asset, provenance, development))]
    status = max((result[0] for result in results), key=SEVERITY.get, default="approved")
    return {**item, "curation_status": status, "curation_reasons": [result[1] for result in results]}
