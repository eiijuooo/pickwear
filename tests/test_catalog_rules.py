import copy
from datetime import date
from pathlib import Path
import unittest

from common.category_l2 import RULES, category_l2, compare_counts
from common.query_terms import COLOR_QUERY_TERMS, PRODUCT_QUERY_TERMS, matched_values
from data_pipeline.curation import curate
from data_pipeline.persona_scores import load_registry, score_items
from data_pipeline.s4_normalize import normalize

ROOT = Path(__file__).resolve().parents[1]
ITEM = {"item_id": "001", "name": "plain shirt", "category_l1": "top", "category_l2": "티셔츠",
        "gender": "unisex", "color": "black", "color_sub": "", "fit": "regular", "price": 100,
        "is_bundle": False, "is_new_item": False, "season": ["spring"], "material": [], "discount_rate": 0}


class CategoryTests(unittest.TestCase):
    def test_every_label_and_order(self):
        self.assertEqual(sum(len(rows) for rows in RULES.values()), 27)
        self.assertEqual(category_l2("top", "긴팔 티셔츠"), "긴소매 티셔츠")
        self.assertEqual(category_l2("top", "티셔츠"), "티셔츠")
        self.assertEqual(category_l2("top", "후드 니트"), "후드")
        self.assertEqual(category_l2("pants", "카고 데님"), "데님")
        self.assertEqual(category_l2("outer", "후드 패딩"), "패딩")

    def test_fallbacks_and_literal_fur_overlap(self):
        self.assertEqual(category_l2("top", None), "상의 기타")
        self.assertEqual(category_l2("pants", "알수없음"), "코튼/기타 팬츠")
        self.assertEqual(category_l2("outer", "재킷"), "재킷/점퍼")
        # SPEC clarification excludes only the fur syllable embedded in jumper.
        self.assertEqual(category_l2("outer", "점퍼"), "재킷/점퍼")

    def test_exact_and_tolerance_are_separate(self):
        items = [{"category_l1": "pants", "category_l2": "데님"}] * 814
        result = next(row for row in compare_counts(items) if row["label"] == "데님")
        self.assertFalse(result["exact"])
        self.assertTrue(result["within_2_percent"])

    def test_shared_dictionary_specificity(self):
        self.assertEqual(matched_values("hundred sky blue", COLOR_QUERY_TERMS), {"skyblue"})
        self.assertEqual(matched_values("블랙 화이트", COLOR_QUERY_TERMS), {"black", "white"})
        self.assertEqual(matched_values("후드집업", PRODUCT_QUERY_TERMS), {"outer"})
        self.assertEqual(matched_values("티셔츠", PRODUCT_QUERY_TERMS), {"top"})


class CurationTests(unittest.TestCase):
    def test_approved(self):
        item = copy.deepcopy(ITEM)
        result = curate(item, {"status": "ok"})
        self.assertEqual(result["curation_status"], "approved")
        self.assertEqual(result["curation_reasons"], [])
        self.assertEqual(item, ITEM)

    def test_all_reasons_accumulate_and_rejected_wins(self):
        item = {**ITEM, "name": "red pants", "price": 0, "category_l2": "상의 기타", "is_bundle": True}
        provenance = [{"attribute": "length", "status": "conflicting_source"}]
        result = curate(item, {"status": "not_found"}, provenance)
        self.assertEqual(result["curation_status"], "rejected")
        self.assertEqual(set(result["curation_reasons"]), {"no_image", "invalid_attribute", "color_mismatch",
                         "category_mismatch", "length_conflict", "l2_unmapped", "bundle"})

    def test_pending_development_only(self):
        dev = curate(ITEM, {"status": "pending"}, development=True)
        final = curate(ITEM, {"status": "pending"}, development=False)
        self.assertEqual((dev["curation_status"], dev["curation_reasons"]), ("flagged", ["image_pending"]))
        self.assertEqual((final["curation_status"], final["curation_reasons"]), ("rejected", ["no_image"]))

    def test_secondary_color_match_prevents_flag(self):
        result = curate({**ITEM, "name": "white shirt", "color_sub": "white"}, {"status": "ok"})
        self.assertNotIn("color_mismatch", result["curation_reasons"])

    def test_each_required_attribute(self):
        for field, value in (("category_l1", "shoe"), ("gender", "unknown"), ("color", None), ("fit", "wide"), ("price", -1)):
            with self.subTest(field=field):
                self.assertIn("invalid_attribute", curate({**ITEM, field: value}, {"status": "ok"})["curation_reasons"])


class PersonaTests(unittest.TestCase):
    def test_registry_rules_and_normalization(self):
        registry = load_registry(ROOT / "persona/persona_registry.json")
        scores, report = score_items([ITEM], registry)
        keys = [persona["key"] for persona in registry["personas"]]
        self.assertAlmostEqual(sum(scores[0][key] for key in keys), 1)
        self.assertTrue(all(scores[0][key] > 0 for key in keys))
        self.assertEqual(report["rule_hits"]["practical:regular_fit"], 1)

    def test_dynamic_persona_keys_smoothing_and_quantiles(self):
        registry = {"score_smoothing": .1, "rule_increment": 1,
                    "price_percentiles": {"low": .3, "high": .7, "method": "linear"},
                    "personas": [{"key": "custom_a", "rules": [{"id": "low", "op": "price_percentile", "bound": "low"}]},
                                 {"key": "custom_b", "rules": []}]}
        items = [{**ITEM, "item_id": str(index), "price": price} for index, price in enumerate((10, 20, 30, 40))]
        scores, _ = score_items(items, registry)
        self.assertAlmostEqual(scores[0]["custom_a"], 1.1/1.2)
        self.assertAlmostEqual(scores[-1]["custom_b"], .5)
        self.assertEqual(set(scores[0]), {"item_id", "custom_a", "custom_b"})


class NormalizeTests(unittest.TestCase):
    def test_columns_discount_dates_lists_and_id(self):
        products = []
        for key, day in (("001", "20261008"), ("002", "20260908"), ("003", "20260907")):
            products.append({"id": key, "name": "1+1 Black shirt", "brand": "Brand", "category": "top",
                             "sub_category": "반팔", "gender": "unisex", "price": 70, "image_url": f"https://x/{day}/a.jpg",
                             "url": "https://example.test", "color_main": "black", "color_sub": None,
                             "fit": "regular", "season": "spring;summer", "material": None})
        items = normalize(products, {row["id"]: 100 for row in products}, {row["id"]: {"status": "ok"} for row in products})
        self.assertEqual([item["item_id"] for item in items], ["001", "002", "003"])
        self.assertTrue(all("is_new_item" not in item and "item_age_days" not in item for item in items))
        self.assertEqual(items[0]["registered_at"], date(2026, 10, 8))
        self.assertEqual(items[0]["season"], ["spring", "summer"])
        self.assertEqual(items[0]["material"], [])
        self.assertAlmostEqual(items[0]["discount_rate"], .3)
        self.assertTrue(items[0]["is_bundle"])
        for text in ("상의", "티셔츠", "봄", "여름", "정핏"):
            self.assertIn(text, items[0]["search_text"])


if __name__ == "__main__":
    unittest.main()
