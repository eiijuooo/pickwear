"""Customer selection scope, separate from immutable observation/scoring policy."""
SELECTION_VERSION = 'customer-style-scope-20261202-six'
INACTIVE_STYLE_IDS = frozenset({'minimal'})
DESCRIPTIONS = {
    'casual': '티셔츠·스웨트·데님 형태에 비례·마감 특징이 함께 보이는 옷을 찾아요.',
    'street': '그래픽·강조된 비례·유틸리티 중 직접 근거와 추가 특징이 있는 옷을 찾아요.',
    'classic': '라펠이나 주름선에 다른 재단·윤곽 근거가 더 있는 옷을 찾아요.',
    'workwear': '작업복형 포켓·보강 봉제와 다른 구조 특징이 함께 보이는 옷을 찾아요.',
    'sporty': '트랙 배색선·지퍼 칼라와 추가 특징이 보이는 운동복형 디자인을 찾아요.',
    'romantic': '레이스·러플·리본과 다른 장식·윤곽 특징이 함께 보이는 옷을 찾아요.',
}


def active_ids(ids):
    return [key for key in ids if key not in INACTIVE_STYLE_IDS]


def selection_context(ids):
    return {'selection_version': SELECTION_VERSION,
            'effective_style_ids': active_ids(ids),
            'inactive_style_ids': [key for key in ids if key in INACTIVE_STYLE_IDS]}
