"""Shared dictionaries for curation now and the later rule parser; no API."""
import re
from common.category_l2 import RULES

COLOR_QUERY_TERMS = {
    "black": ("black", "블랙", "검정", "검은"),
    "gray": ("gray", "grey", "charcoal", "그레이", "회색", "차콜"),
    "navy": ("navy", "네이비", "남색"), "brown": ("brown", "브라운", "갈색"),
    "blue": ("blue", "블루", "파랑", "파란"), "khaki": ("khaki", "카키"),
    "beige": ("beige", "베이지"), "white": ("white", "화이트", "흰색", "하양"),
    "ivory": ("ivory", "cream", "아이보리", "크림"),
    "skyblue": ("skyblue", "sky blue", "스카이블루", "하늘색"),
    "wine": ("wine", "burgundy", "와인", "버건디"), "green": ("green", "그린", "초록", "녹색"),
    "pink": ("pink", "핑크", "분홍"), "purple": ("purple", "퍼플", "보라"),
    "red": ("red", "레드", "빨강", "빨간"), "yellow": ("yellow", "옐로", "노랑", "노란"),
    "mint": ("mint", "민트"), "orange": ("orange", "오렌지", "주황"),
    "silver": ("silver", "실버", "은색")}
CATEGORY_LABELS = {"top": "상의", "pants": "바지", "outer": "아우터"}
COLOR_LABELS = {key: values[-1] for key, values in COLOR_QUERY_TERMS.items()}
FIT_LABELS = {"regular": "레귤러 정핏", "over": "오버핏 루즈 박시", "slim": "슬림 타이트"}
SEASON_LABELS = {"spring": "봄", "summer": "여름", "fall": "가을", "winter": "겨울"}
PRODUCT_QUERY_TERMS = {category: tuple(dict.fromkeys(
    word for _, words, _ in rules for word in words)) for category, rules in RULES.items()}
PRODUCT_QUERY_TERMS["top"] += ("t-shirt", "tshirt", "shirt", "hoodie", "sweater", "sweatshirt", "블라우스")
PRODUCT_QUERY_TERMS["pants"] += ("pants", "jeans", "trousers", "shorts", "바지", "팬츠")
PRODUCT_QUERY_TERMS["outer"] += ("jacket", "coat", "blazer", "자켓", "재킷", "점퍼", "후드집업", "가죽자켓")


def matched_values(text, dictionary):
    """Longest overlapping terms win; equal terms retain all possible labels.

    Latin terms require letter boundaries (red must not match hundred).
    Korean terms use the SPEC substring convention. Disjoint terms accumulate.
    """
    text = (text or "").casefold()
    hits = []
    for value, words in dictionary.items():
        for word in words:
            pattern = re.escape(word.casefold())
            if word.isascii():
                pattern = r"(?<![a-z])" + pattern + r"(?![a-z])"
            for match in re.finditer(pattern, text):
                hits.append((match.start(), match.end(), value))
    return {value for start, end, value in hits
            if not any(a <= start and b >= end and b-a > end-start for a, b, _ in hits)}
