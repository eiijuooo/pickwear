"""Reviewed source phrases and user-approved SPEC 4.3 expectations."""
import unittest
from common.category_l2 import category_l2, match_rule, RULES


class ApprovedCategoryTests(unittest.TestCase):
    def test_reviewed_pants_phrase_and_general_synonym(self):
        # Reviewed raw text of 7376476; rule is phrase-based, never ID-based.
        self.assertEqual(category_l2("pants", "츄리닝 팬츠"), "스웨트/트레이닝")
        self.assertEqual(category_l2("pants", "츄리닝"), "스웨트/트레이닝")
        self.assertEqual(match_rule("pants", "츄리닝 팬츠")["order"], 4)

    def test_existing_priority_and_category_scope(self):
        self.assertEqual(category_l2("pants", "데님 츄리닝"), "데님")
        self.assertEqual(category_l2("pants", "카고 츄리닝"), "카고/워크")
        self.assertEqual(category_l2("pants", "슬랙스 츄리닝"), "슬랙스")
        self.assertEqual(category_l2("outer", "츄리닝"), "재킷/점퍼")

    def test_reviewed_fur_and_preserved_jumper_boundary(self):
        # 5492383: sub_category=퍼, name contains FUR JACKET.
        self.assertEqual(category_l2("outer", "퍼"), "플리스/무스탕")
        self.assertEqual(category_l2("outer", "점퍼"), "재킷/점퍼")
        self.assertEqual(category_l2("outer", "퍼 점퍼"), "플리스/무스탕")

    def test_approved_reference_counts(self):
        counts = {label: expected for rules in RULES.values() for label, _, expected in rules}
        self.assertEqual(counts["스웨트/트레이닝"], 769)
        self.assertEqual(counts["코튼/기타 팬츠"], 876)
        self.assertEqual(counts["플리스/무스탕"], 179)
        self.assertEqual(counts["재킷/점퍼"], 1155)
