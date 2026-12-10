"""2026-12-09 sale-purpose exclusion, preserving earlier policies for rollback."""
import re

VERSION = 'general-clothing-eligibility-20261209-r5'
DEDICATED = re.compile(r'짐\s*웨어|헬스\s*(?:복|웨어|반바지)|운동복|러닝복|요가복|필라테스복|'
    r'(?<![a-z])(?:gym\s*wear|activewear|fitness\s*(?:wear|top)|yoga\s*wear)(?![a-z])', re.I)
RUNNING = re.compile(r'러닝|런닝|(?<![a-z])running(?![a-z])', re.I)
PERFORMANCE = re.compile(r'드라이\s*핏|퀵드라이|기능성|UV\s*차단|리펠|메쉬|멀티스포츠|'
    r'운동|조깅|투인원|2\s*in\s*1|브리프\s*라인드|언라인드|퍼포먼스|초경량', re.I)
PURPOSE_CATEGORY = frozenset(('요가팬츠','요가복','필라테스복','피트니스탑','피트니스 탑',
    '러닝팬츠','러닝복','헬스복','스포츠','클라이밍 산악용 트레이닝'))
AMBIGUOUS = re.compile(r'헬스|피트니스|골프|테니스|러닝|런닝|(?<![a-z])(?:gym|fitness|running)(?![a-z])', re.I)
# Titles describing a graphic/motif, rather than the purpose of the sold garment.
MOTIF = re.compile(r'요가\s*베어|running\s*fever|러닝\s*모먼트', re.I)
MESSAGES = {
    'dedicated_exercise_sale': '등록 품목·판매명에 운동 전용 용도가 명시되어 서비스 대상에서 제외',
    'exercise_sale_review': '판매명의 운동 용도와 일상 패션용의 경계가 불명확하여 확인 전 제외',
}


def classify(item, previous):
    result = dict(previous, policy_version=VERSION)
    if result['status'] == 'excluded':
        return result
    name = str(item.get('name') or '')
    category = str(item.get('sub_category_raw') or '').strip()
    strong = DEDICATED.search(name)
    functional = RUNNING.search(name) and PERFORMANCE.search(name)
    if strong or functional or category in PURPOSE_CATEGORY:
        result.update(status='excluded', reason='dedicated_exercise_sale',
            message=MESSAGES['dedicated_exercise_sale'],
            matched_text=strong.group() if strong else category if category in PURPOSE_CATEGORY else name,
            evidence_fields=['sub_category_raw','name'],
            image_observation='sale_purpose_from_registration_not_inferred_from_appearance')
        result.pop('purchase_count', None)
    elif result['status'] == 'eligible' and AMBIGUOUS.search(name) and not MOTIF.search(name):
        result.update(status='review', reason='exercise_sale_review',
            message=MESSAGES['exercise_sale_review'], matched_text=AMBIGUOUS.search(name).group(),
            evidence_fields=['name'])
        result.pop('purchase_count', None)
    return result
