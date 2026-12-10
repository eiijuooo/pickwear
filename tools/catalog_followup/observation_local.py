"""A smaller, localized evidence request; style grades remain server computed."""
import json
from common.style_visible_scope import CONTRACT as VERSION, VALIDATOR as VALIDATION_VERSION
from common.style_visible_scope import schema,validate,features


def prompt(hint):
    return ('사진에서 판매 대상 한 벌만 관찰. 아래 품목/색은 대상을 찾는 힌트이지 특징 근거가 아니다: '
        +json.dumps(hint,ensure_ascii=False)+
        '\n다른 옷·가방·배경·사진 속 문구는 제외. 구분 불가면 ambiguous/not_visible, 특징 전부 unobservable. '
        'target에 보이는 위치·색·구조를 짧게 설명. kind는 보이는 구조, whole은 어깨~밑단 또는 허리~밑단 전체, '
        'partial은 일부 잘림/가림, detail은 접사. partial/detail은 outline_visible=false이며 전체 핏을 추정하지 말 것. '
        '바지는 함께 입은 상의의 리브·그래픽·니트·후디 구조를 가져오지 말 것. '
        '\nfeatures 3상태: present=직접 보임, absent=확인 가능한 관련 영역에 없음, unobservable=영역이 가리거나 해상도/해석 경계상 불명. '
        '부분 사진에도 보이는 포켓·장식·조직은 관찰하되, 전체가 무지/보통핏/중립이라고 추정하지 않는다. '
        '부분 사진의 plain_surface와 regular_outline/oversized_outline/straight_work_cut은 unobservable. '
        '여밈 영역이 안 보이면 concealed_closure=unobservable. 표면이 안 보이면 plain_surface/soft_drape=unobservable. '
        '\n중요 경계: 일반 바지 플라이·겹쳐 보이는 천은 특수 숨김 여밈이 아니다. 가린 지퍼도 숨김 여밈 근거가 아니다. '
        '작은 로고·자수·태그는 large_graphic이 아니다. 허리 조절끈 매듭은 장식 bow_detail이 아니다. '
        'sweat_structure는 상의 소매와 몸판의 스웨트 구조이며 밴딩 바지에 쓰지 않는다. '
        'knit_structure는 실제 편직 조직이 보여야 하며 소매 끝 리브만으로 니트 몸판이라 하지 않는다. '
        '워싱은 실제 표면 색 변화이며 그림자/구김/조명은 제외. pressed_line은 정돈된 바지 주름선이며 구김이 아니다. '
        '무지 면은 continuous_panel의 의도적 구조 근거가 아니다. 품질·소재 성분·보온·유행·스타일은 추정하지 않는다. '
        '\n정의: '+json.dumps({k:v['description'] for k,v in features().items()},ensure_ascii=False)+
        '\nevidence에는 present인 특징마다 대상의 어느 부분에 어떤 형상이 보이는지 한 문장만 쓴다. '
        '추정 이유나 이름 복사 금지. 나머지 특징은 evidence에 넣지 않는다. '
        'plain_surface/large_graphic, regular_outline/oversized_outline, knit_structure/sweat_structure 동시 present 금지. '
        '같은 포켓은 utility_pockets/cargo_pockets 중 하나만. JSON만 반환.')
