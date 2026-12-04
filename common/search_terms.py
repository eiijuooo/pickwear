"""Search-specific grouping over shared SPEC dictionaries, without changing curation."""
from common.category_l2 import RULES
from common.query_terms import COLOR_QUERY_TERMS, PRODUCT_QUERY_TERMS

GENDER_TERMS = {"men": ("남자", "남성", "맨즈"), "women": ("여자", "여성", "우먼"),
                "unisex": ("유니섹스", "남녀공용")}
FIT_TERMS = {"over": ("오버핏", "루즈", "박시"), "slim": ("슬림", "타이트"),
             "regular": ("레귤러", "정핏")}
SEASON_TERMS = {"spring": ("봄",), "summer": ("여름", "한여름"),
                "fall": ("가을",), "winter": ("겨울", "한겨울"),
                "spring+summer": ("ss",), "fall+winter": ("fw",)}
GENERAL_CATEGORY_TERMS = {"top": ("상의", "탑"), "pants": ("바지", "팬츠", "pants"),
                          "outer": ("아우터", "외투")}
L2_PARENT = {label: category for category, rows in RULES.items() for label, _, _ in rows}
L2_TERMS = {label: tuple(words) for rows in RULES.values() for label, words, _ in rows if words}
# Query terms distinguish a named hoodie from a zip-up; source normalization is unchanged.
L2_TERMS["후드집업"] = ("후드집업", "후드 집업", "집업")
L2_TERMS["재킷/점퍼"] = ("재킷", "자켓", "점퍼", "jacket")
L2_TERMS["코튼/기타 팬츠"] = ("치노", "코튼팬츠", "코튼 팬츠")
L2_TERMS["레더 재킷"] += ("가죽자켓", "가죽 자켓", "가죽 재킷", "레더 자켓", "레더 재킷")
L2_TERMS["집업/트랙탑"] += ("트랙탑",)
L2_TERMS["티셔츠"] += ("t-shirt", "tshirt")
# Shared PRODUCT_QUERY_TERMS supplies the English synonyms, grouped here for Q2.
ENGLISH_L2 = {"shirt": "셔츠/블라우스", "hoodie": "후드", "sweater": "니트/스웨터",
              "sweatshirt": "맨투맨/스웨트셔츠", "jeans": "데님", "trousers": "슬랙스",
              "shorts": "쇼츠", "coat": "코트", "blazer": "블레이저"}
for word, label in ENGLISH_L2.items():
    if any(word in terms for terms in PRODUCT_QUERY_TERMS.values()):
        L2_TERMS[label] += (word,)
AMBIGUOUS_PREFERENCE = {"가디건": "가디건", "플리스": "플리스/무스탕", "집업": "후드집업",
                        "트랙": "스웨트/트레이닝", "저지": "집업/트랙탑", "수트": "블레이저"}
SPECIFIC_SUPERSEDES = {"후드집업": {"후드"}, "레더 재킷": {"재킷/점퍼"},
                      "긴소매 티셔츠": {"티셔츠"}, "플리스/무스탕": {"재킷/점퍼"}}
STOP_WORDS = ("옷", "추천", "좀", "것", "입을", "찾아줘", "해주세요")
# These initial dictionaries annotate intent only; M2 adds no situation score.
SITUATIONS = {
    "work": {"terms": ("출근", "면접"), "preferred": ("셔츠/블라우스", "슬랙스", "블레이저"), "avoid": ("쇼츠",)},
    "date": {"terms": ("데이트", "소개팅"), "preferred": ("셔츠/블라우스", "니트/스웨터", "슬랙스", "코트"), "avoid": ("스웨트/트레이닝",)},
    "exercise": {"terms": ("운동", "헬스"), "preferred": ("스웨트/트레이닝", "레깅스"), "avoid": ("슬랙스",)},
    "travel": {"terms": ("여행",), "preferred": ("티셔츠", "코튼/기타 팬츠"), "avoid": ()},
    "wedding": {"terms": ("결혼식 하객", "결혼식", "하객"), "preferred": ("셔츠/블라우스", "슬랙스", "블레이저"), "avoid": ("쇼츠", "스웨트/트레이닝")},
    "outdoor": {"terms": ("캠핑", "페스티벌"), "preferred": ("카고/워크", "윈드브레이커"), "avoid": ()},
    "casual": {"terms": ("집앞", "편한 차림"), "preferred": ("티셔츠", "스웨트/트레이닝"), "avoid": ()}}
