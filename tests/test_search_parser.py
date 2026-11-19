import json
from pathlib import Path
import unittest
from search_engine.query_parser import parse_query
from search_engine.engine import merge_ai

ROOT = Path(__file__).resolve().parents[1]


class SearchParserTests(unittest.TestCase):
    def test_reviewed_examples(self):
        cases = json.loads((ROOT / "evaluation/m2_parser_cases.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 50)
        for case in cases:
            with self.subTest(query=case["query"]):
                actual = parse_query(case["query"])
                for field, expected in case["expected"].items():
                    self.assertEqual(actual[field], expected)
                self.assertTrue(all(value == "rule" for value in actual["sources"].values()))

    def test_ai_cannot_overwrite_rules_or_add_invalid_values(self):
        parsed = parse_query("검정 와이드 슬랙스")
        merged = merge_ai(parsed, {"colors": ["pink"], "categories_l2": ["후드"],
                                  "fit": "wide", "season": ["winter", "invalid"], "price_max": 1})
        self.assertEqual(merged["colors"], ["black"])
        self.assertEqual(merged["categories_l2"], ["슬랙스"])
        self.assertIsNone(merged["fit"])
        self.assertEqual(merged["season"], ["winter"])
        self.assertIsNone(merged["price_max"])
        self.assertEqual(merged["sources"]["season"], "llm")
