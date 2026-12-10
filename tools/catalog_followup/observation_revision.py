"""Clarify observations, not the r2 style definitions or acceptance criteria."""
from . import observation_contract as previous

VERSION = 'visible-target-features-v8-scope-20261208-r1'
VALIDATION_VERSION = 'target-visibility-guard-v6-r4-scope-r1'


def schema():return previous.schema()


def prompt(hint):
    return (previous.prompt(hint)+'\n착용/경계 사진의 관찰 순서: '
        '먼저 등록 품목에 해당하는 옷 하나의 위치·색을 target.description에 적는다. '
        '바지라면 허리선부터 두 밑단까지 대상이고, 상의의 프린트·칼라·후드·원단은 관찰에서 완전히 제외한다. '
        '허리선이나 밑단이 다른 옷·가방·프레임에 가려지면 partial로 기록하고 전체 윤곽은 unobservable이다. '
        '뒷모습이면 정면 여밈과 보이지 않는 장식은 unobservable; 뒷면이 무지라는 이유로 전체 표면이 무지라고 확정하지 않는다. '
        '작은 가슴/허벅지 로고, 부착 태그, 작은 자수는 large_graphic이 아니다. '
        'large_graphic은 대상 옷의 넓은 영역을 차지하는 눈에 띄는 프린트/그래픽이 실제 보일 때만 present다. '
        '작은 로고 때문에 plain_surface와 large_graphic을 동시에 present로 하지 않는다. '
        'bow_detail은 장식 리본이다. 허리 조절용 끈을 묶은 매듭은 장식 리본의 근거가 아니다. '
        'utility_straps는 실제 유틸리티 끈/스트랩 구조다. 일반 벨트 고리나 허리 조절끈을 대신 쓰지 않는다. '
        '포켓 하나를 utility_pockets와 cargo_pockets 두 근거로 중복하지 않는다. '
        '여밈 부위가 보인다는 것과 concealed_closure가 확인됐다는 것은 별개다. '
        '일반 플라이/겹침만 보이면 숨김 여밈의 직접 관찰로 쓰지 않는다. '
        '니트는 실제 편직 조직이 보이는지 확인하며, 골지 소매/밑단만으로 몸판을 니트라고 추정하지 않는다. '
        '판별되지 않으면 해당 특징을 unobservable로 남긴다. 중립·다른 스타일·보류도 정상 결과다.')


def validate(value,binding,expected,hint):
    result=previous.validate(value,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION,
                  prior_validator_version=previous.VALIDATION_VERSION)
    return result
