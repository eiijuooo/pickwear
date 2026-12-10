"""New paid-batch proposal only. Preserve the r2 rules and strict v6 hold gates."""
import hashlib
import json
from tools.catalog_final import resume_contract as previous

VERSION = 'visible-target-features-v7-reobserve-20261208-r1'
VALIDATION_VERSION = 'target-visibility-guard-v6-r4-reobserve-r1'
LOCATION = {
    'top':'판매 대상은 상의다. 함께 입은 바지·치마·재킷은 대상이 아니다.',
    'pants':'판매 대상은 하의 바지다. 위에 입은 티셔츠·스웨트셔츠·후디의 특징은 대상이 아니다.',
    'outer':'판매 대상은 아우터다. 안에 입은 이너·하의는 대상이 아니다.',
}


def schema():
    return previous.schema()


def target_hint(row):
    return previous.target_hint(row)


def prompt(hint):
    scope=LOCATION.get(hint.get('category_l1'),'판매 대상 의류 하나만 식별한다.')
    return (scope+'\n'+previous.prompt(hint)+'\n최종 재확인: '+scope+
        ' 등록 정보는 위치를 찾는 힌트이며 실제 사진 근거를 대신하지 않는다. '
        'sweat_structure 정의는 소매·몸판을 가진 스웨트/후디 상의 구조다. '
        '바지의 밴딩·기모 추정·스웨트 판매명은 이 특징의 근거가 아니며, 바지에는 이 상의 구조를 unobservable로 둔다. '
        '니트의 편직 고리가 안 보이면 상품명으로 knit_structure를 채우지 않는다. '
        '일반 바지 플라이·버튼이나 여밈이 안 보이는 뒷모습은 concealed_closure의 직접 근거가 아니다. '
        '작은 로고를 large_graphic으로 확대 해석하지 않는다. 두 포켓명이 같은 포켓을 가리키면 한 번만 기록한다. '
        '일반 티셔츠와 셔츠/폴로의 칼라·앞 여밈을 구분한다. '
        '대상을 확인할 수 없거나 전체 윤곽이 안 보이면 불확실·partial/detail을 그대로 반환한다. '
        '이전 답이나 기대 스타일은 입력하지 않았으므로 특정 스타일을 맞추려 하지 않는다.')


def prompt_hash(hint):
    return hashlib.sha256(prompt(hint).encode()).hexdigest()


def validate(value,binding,expected,hint):
    result=previous.validate(value,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION,
                  prior_validator_version=previous.VALIDATION_VERSION)
    return result
