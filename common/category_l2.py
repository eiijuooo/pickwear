"""SPEC 4.3: ordered substring matching, 26 groups plus the top fallback."""
TOLERANCE = 0.02
RULES = {
    "top": [
        ("후드", ("후드",), 510),
        ("맨투맨/스웨트셔츠", ("맨투맨", "스웨트"), 350),
        ("니트/스웨터", ("니트", "스웨터", "가디건", "풀오버", "터틀넥", "크루넥"), 591),
        ("긴소매 티셔츠", ("긴소매", "긴팔", "롱슬리브", "래글런"), 228),
        ("카라/헨리넥", ("카라", "폴로", "피케", "헨리"), 160),
        ("민소매", ("민소매", "나시", "슬리브리스", "탱크", "베스트", "뷔스티에", "캐미", "홀터", "오프숄더", "브라"), 84),
        ("티셔츠", ("티셔츠", "반팔", "반소매", "티"), 1067),
        ("셔츠/블라우스", ("셔츠", "블라우스"), 415),
        ("집업/트랙탑", ("집업", "트랙", "저지", "피스테", "플리스", "아노락"), 45),
        ("상의 기타", (), 20)],
    "pants": [
        ("데님", ("데님", "청바지", "진"), 815),
        ("카고/워크", ("카고", "퍼티그", "파라슈트", "카펜터", "워크", "더블니", "유틸리티", "페인터"), 452),
        ("슬랙스", ("슬랙스", "슬렉스", "수트", "정장", "트라우저"), 274),
        ("스웨트/트레이닝", ("스웨트", "트레이닝", "조거", "트랙", "플리스", "저지", "츄리닝"), 769),
        ("쇼츠", ("쇼츠", "반바지", "숏", "버뮤다", "하프"), 195),
        ("레깅스", ("레깅스",), 70),
        ("스커트팬츠", ("스커트", "치마"), 22),
        ("코튼/기타 팬츠", (), 876)],
    "outer": [
        ("패딩", ("패딩", "다운", "푸퍼", "파카"), 477),
        ("코트", ("코트", "트렌치"), 180),
        ("블레이저", ("블레이저", "블레이져", "수트"), 67),
        ("가디건", ("가디건",), 264),
        ("후드집업", ("후드집업", "후드", "집업"), 853),
        ("플리스/무스탕", ("플리스", "무스탕", "퍼"), 179),
        ("윈드브레이커", ("윈드브레이커", "바람막이", "아노락", "트랙"), 218),
        ("레더 재킷", ("레더", "가죽", "바이커"), 74),
        ("재킷/점퍼", (), 1155)]}


def category_l2(category, text):
    match = match_rule(category, text)
    return match["label"] if match else None


def match_rule(category, text):
    """Return the first matching rule, with an auditable keyword and order."""
    text = (text or "").casefold()
    for order, (label, keywords, _) in enumerate(RULES.get(category, []), start=1):
        for word in keywords:
            candidate = text.replace("점퍼", "") if word == "퍼" else text
            if word in candidate:
                return {"label": label, "keyword": word, "order": order}
        if not keywords:
            return {"label": label, "keyword": None, "order": order}
    return None


def compare_counts(items):
    from collections import Counter
    counts = Counter((item["category_l1"], item["category_l2"]) for item in items)
    return [{"category": category, "label": label, "expected": expected,
             "actual": counts[(category, label)], "exact": counts[(category, label)] == expected,
             "within_2_percent": abs(counts[(category, label)] - expected) <= expected * TOLERANCE}
            for category, rules in RULES.items() for label, _, expected in rules]
