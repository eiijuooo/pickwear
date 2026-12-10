"""Customer coverage from original spans, separate from the A4 residual contract."""
import re

VERSION = 'query-coverage-v1'
TOKEN = re.compile(r'[\w%]+', re.UNICODE)
GRAMMAR = re.compile(r'^(?:첫|때|때는|때에|입을|입는|입고|입으려고|옷을|옷|좀|조금|더|찾고|싶어요|찾아요|해주세요|주세요|원해요|좋겠어요|좋아요|있나요|어울리는|것|걸|이|그|이런|그런|사진|사진처럼|같은|처럼|수|있는|으로|로|은|는|을|를|이랑|랑|하고)$')
MOOD = re.compile(r'(?:단정|깔끔|차분|심플|미니멀|캐주얼|클래식|편안|시원|따뜻|화려|멋있|예쁜|무난|분위기|느낌)')
UNSUPPORTED = (
    ('delivery', re.compile(r'배송|도착|수령|택배'), '배송·도착 시점'),
    ('material_ratio', re.compile(r'(?:면|코튼|울|모|캐시미어|폴리(?:에스터)?|나일론|린넨|리넨|실크|레이온|아크릴)\s*\d+(?:\.\d+)?\s*(?:%|퍼센트)|소재\s*함량|혼용률'), '소재 함량'),
    ('discount_ratio', re.compile(r'할인[^,;.!?\n]{0,16}\d+\s*%|\d+\s*%\s*(?:이상\s*)?할인'), '지정한 할인율'),
    ('measurement', re.compile(r'\d+(?:\.\d+)?\s*(?:cm|mm|센티|밀리)|정확한\s*(?:치수|사이즈)'), '정확한 치수'),
    ('inventory', re.compile(r'재고|구매\s*가능|품절'), '실시간 판매 상태'),
    ('performance', re.compile(r'방수|발수|흡습|속건|기능성|보온성|구김\s*없'), '실측 성능'),
)
RELATIVE = re.compile(r'(?:사진|이것|이거|원본|참고)[^.!?\n]{0,50}(?:보다|비해)[^.!?\n]{0,60}(?:통|핏|폭|너비|좁|넓)')
CLAUSES = re.compile(r'(?:[^,;.!?\n]|(?<=\d)\.(?=\d))+')


def build(parsed, spans, text_vector_used):
    raw = parsed.get('raw', '')
    missing = []
    covered = []
    for match in CLAUSES.finditer(raw):
        text = match.group().strip()
        reasons = [label for _, pattern, label in UNSUPPORTED if pattern.search(text)]
        if RELATIVE.search(text):
            reasons.append('참고 사진 대비 치수·핏 차이')
        if reasons:
            missing.append({'expression': text, 'requirements': list(dict.fromkeys(reasons))})
            covered.append((match.start(), match.end()))
    fragments = []
    for token in TOKEN.finditer(raw):
        a, b = token.span()
        if any(a < end and b > start for start, end, *_ in spans):
            continue
        if any(a >= start and b <= end for start, end in covered) or GRAMMAR.fullmatch(token.group()):
            continue
        # Adjacent unconsumed words remain one original phrase; removed spans
        # are never joined into a new sentence such as "첫 때 단정한".
        if fragments and raw[fragments[-1][1]:a].isspace():
            fragments[-1] = (fragments[-1][0], b)
        else:
            fragments.append((a, b))
    phrases = [raw[a:b] for a, b in fragments]
    mood = [text for text in phrases if MOOD.search(text)]
    unknown = [text for text in phrases if text not in mood]
    return {'version': VERSION, 'unsupported_requirements': missing,
            'unconfirmed_phrases': unknown, 'semantic_phrases': mood,
            'text_vector_used': bool(text_vector_used),
            'rule_situation': parsed.get('situation'),
            'rule_preferred_terms': parsed.get('preferred_terms', []),
            'rule_avoid_terms': parsed.get('avoid_terms', []),
            'meaning_guaranteed': False}
