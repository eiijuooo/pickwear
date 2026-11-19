from datetime import date
from types import SimpleNamespace
import unittest
from common.schema import ParsedQuery
from search_engine.config import DEFAULT_MODES
from search_engine.query_parser import parse_details
from search_engine.retrieval import keyword_score, keyword_candidates, merge_candidates
from search_engine.filters import rank_candidates


def item(key="001", **changes):
    return {"item_id": key, "name": "검정 슬랙스", "category_l1": "pants", "category_l2": "슬랙스",
            "color": "black", "color_sub": "", "curation_status": "approved", "curation_reasons": [],
            "price": 50000, "fit": "regular", "season": ["winter"], "gender": "men",
            "registered_at": date(2026, 1, 1), "search_text": "검정 슬랙스", "has_embedding": True, **changes}


class SearchCoreTests(unittest.TestCase):
    def test_keyword_formula_and_date_tiebreak(self):
        parsed, spans = parse_details("검정 슬랙스")
        self.assertEqual(keyword_score(item(), parsed, spans, DEFAULT_MODES), 5.5)
        catalog = SimpleNamespace(items={"001": item(), "002": item("002", registered_at=date(2026, 2, 1), has_embedding=False)})
        found = keyword_candidates(catalog, parsed, spans, DEFAULT_MODES)
        self.assertEqual([r["item_id"] for r in found], ["002", "001"])

    def test_modes_and_color_curation_block_attribute_signals(self):
        parsed, spans = parse_details("검정 슬랙스")
        off = {**DEFAULT_MODES, "COLOR_MAIN": "off"}
        self.assertEqual(keyword_score(item(), parsed, spans, off), 3)
        bad = item(curation_reasons=["color_mismatch"])
        self.assertEqual(keyword_score(bad, parsed, spans, DEFAULT_MODES), 3)
        catalog = SimpleNamespace(items={"001": bad})
        result, _ = rank_candidates([{"item_id": "001", "vector_score": 0.5, "keyword_score": 3}],
                                    catalog, parsed, DEFAULT_MODES, 1, "vector")
        self.assertEqual(result[0]["score_components"]["color"], 0)

    def test_joint_restriction_requires_both_filter(self):
        parsed, _ = parse_details("검정 슬랙스")
        catalog = SimpleNamespace(items={"001": item(), "002": item("002", color="white", category_l2="데님")})
        candidates = [{"item_id": "001", "vector_score": 0, "keyword_score": 0},
                      {"item_id": "002", "vector_score": 1, "keyword_score": 0}]
        for mode, expected in (("soft", "002"), ("off", "002"), ("filter", "001")):
            rows, trace = rank_candidates(candidates, catalog, parsed, {**DEFAULT_MODES, "COLOR_MAIN": mode}, 1, "vector")
            self.assertEqual(rows[0]["item_id"], expected)
            self.assertEqual(trace["joint_filter_applied"], mode == "filter")
        rows, trace = rank_candidates(candidates, catalog, parsed, {**DEFAULT_MODES, "SUB_CATEGORY": "soft", "COLOR_MAIN": "filter"}, 1, "vector")
        self.assertFalse(trace["joint_filter_applied"])

    def test_relax_season_then_gender_never_price(self):
        parsed = ParsedQuery(raw="", gender="women", season=["summer"], price_max=60000).model_dump()
        catalog = SimpleNamespace(items={"001": item(), "002": item("002", price=70000)})
        candidates = [{"item_id": key, "vector_score": 1, "keyword_score": 0} for key in catalog.items]
        rows, trace = rank_candidates(candidates, catalog, parsed, {**DEFAULT_MODES, "SEASON": "filter"}, 2, "vector")
        self.assertEqual(trace["relaxed"], ["season", "gender"])
        self.assertEqual([r["item_id"] for r in rows], ["001"])
        rows, trace = rank_candidates(candidates, catalog, parsed, {**DEFAULT_MODES, "GENDER": "off"}, 2, "vector")
        self.assertEqual(trace["relaxed"], [])

    def test_score_weights_and_off(self):
        parsed = ParsedQuery(raw="", categories_l2=["슬랙스"], colors=["black"], fit="regular", season=["winter"]).model_dump()
        catalog = SimpleNamespace(items={"001": item()})
        c = [{"item_id": "001", "vector_score": 0.5, "keyword_score": 0}]
        rows, _ = rank_candidates(c, catalog, parsed, DEFAULT_MODES, 1, "vector")
        self.assertAlmostEqual(rows[0]["score"], 0.85)
        rows, _ = rank_candidates(c, catalog, parsed, {k:"off" for k in DEFAULT_MODES}, 1, "vector")
        self.assertEqual(rows[0]["score"], 0.5)

    def test_merge_unique_keeps_vector_and_missing_embedding(self):
        result = merge_candidates([{"item_id": "001", "vector_score": .8, "keyword_score": 0}],
                                  [{"item_id": "001", "vector_score": 0, "keyword_score": 3},
                                   {"item_id": "002", "vector_score": 0, "keyword_score": 5}])
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["vector_score"], .8)
        self.assertEqual(result[1]["vector_score"], 0)

    def test_unmapped_kind_and_rejected_curation(self):
        parsed, spans = parse_details("검정 슬랙스")
        bad = item(curation_reasons=["l2_unmapped"])
        catalog = SimpleNamespace(items={"001": bad, "002": item("002", curation_status="rejected")})
        candidates = [{"item_id": key, "vector_score": 0.5, "keyword_score": 0} for key in catalog.items]
        rows, details = rank_candidates(candidates, catalog, parsed,
            {**DEFAULT_MODES, "COLOR_MAIN":"filter"}, 1, "vector")
        self.assertEqual([r["item_id"] for r in rows], ["001"])
        self.assertEqual(rows[0]["score_components"]["category"], 0)
        self.assertFalse(details["joint_filter_applied"])

    def test_soft_gender_does_not_filter_or_invent_bonus(self):
        parsed = ParsedQuery(raw="", gender="women").model_dump()
        catalog = SimpleNamespace(items={"001": item()})
        candidates = [{"item_id":"001", "vector_score":0.5, "keyword_score":0}]
        rows, details = rank_candidates(candidates, catalog, parsed,
            {**DEFAULT_MODES, "GENDER":"soft"}, 1, "vector")
        self.assertEqual(rows[0]["score"], 0.5)
        self.assertEqual(details["relaxed"], [])
