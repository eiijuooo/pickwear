"""Garment-relative visibility contract; r2 style scoring is unchanged."""
import copy
import json
import re
from common import style_visible_scope as base
from common.style_visible_admission import reasons

VERSION='visible-target-features-v12-garment-20261209-r1'
VALIDATION_VERSION='garment-relative-visibility-20261209-r1'
MAX_NOTE=90
OCCLUDED_WAIST=re.compile(r'허리.{0,8}(?:가려|가려진|덮여|보이지)|(?:상의|셔츠).{0,8}허리.{0,5}덮')


def schema():
    value=copy.deepcopy(base.schema())
    value['properties']['evidence'].pop('maxItems')
    value['properties']['evidence']['items']['properties']['detail']['maxLength']=MAX_NOTE
    return value


def prompt(hint):
    definitions={k:v['description'] for k,v in base.features().items()}
    return ('이 사진에서 판매 의류 한 벌만 관찰한다. 식별 힌트(시각 근거 아님): '+json.dumps(hint,ensure_ascii=False)+
        '\n처음부터 사진을 확인하라. 이전 관찰의 partial 판정을 따르지 않는다. 사람의 얼굴/머리/발/다른 옷이 잘린 것은 판매 의류가 잘린 것과 다르다. '
        'target.view는 판매 의류 자체의 가시 범위다. 상의는 목/어깨부터 밑단, 하의는 허리부터 밑단이 보여야 whole. '
        '상의에 가려진 바지 허리, 잘린 의류 밑단, 가방 등 가림은 partial. 접사는 detail. '
        'whole이라도 앞/뒤를 구분하며 보이지 않는 반대편은 추정하지 않는다. 옷이 완전히 보이면 모델 몸 전체가 잘렸다는 이유로 partial로 하지 않는다. '
        'description에 판매 의류의 위치·보이는 면·가린 부위를 짧게 한국어로 쓴다. '
        '\n특징은 present/absent/unobservable. present의 독립적인 시각 근거만 evidence에 한국어 90자 이내로 쓴다. '
        'absent는 관련 부위가 보여 확인했을 때만; 가림/흐림은 unobservable. 모르는 특징 때문에 보이는 다른 특징까지 지우지 않는다. '
        'partial/detail이면 전체 윤곽·전체 무지 판정을 하지 않는다: outline_visible=false 및 regular_outline/oversized_outline/straight_work_cut/plain_surface는 unobservable. '
        '이때도 보이는 큰 그래픽·카고 포켓·단추·편직·장식은 관찰 가능하다. closure_visible=false이면 concealed_closure는 unobservable. '
        '\n정의 경계: 보통 바지 플라이/숨겨진 지퍼는 특수 숨김 여밈이 아니다. 완전히 보이는 의도적 덮개 구조만 concealed_closure의 근거다. '
        '평범한 평면은 continuous_panel이 아니다. 허리 조절끈은 bow_detail이 아니다. 작은 자수/로고는 large_graphic이 아니다. '
        'hood/리브만으로 sweat_structure를 확정하지 않는다. 실제 몸판 편직이 보이면 knit_structure이고 sweat_structure와 동시 판정하지 않는다. '
        '하의에 상의의 스웨트·후드·니트·그래픽 근거를 가져오지 않는다. 상의 구조 sweat_structure는 바지에 적용하지 않는다. '
        'plain_surface와 지배적 큰 그래픽은 동시에 present일 수 없다. 자연 구김을 pressed_line, 그림자를 washed_surface로 판단하지 않는다. '
        '뒷면에서 앞의 라펠/칼라 앞여밈을 추정하지 않는다. 가격·브랜드·상품명·색을 스타일 근거로 쓰지 않는다. '
        '원단 성분·촉감·기모·보온·품질은 관찰하지 않는다. 스타일 이름/점수도 답하지 않는다. '
        '\n허용 특징의 정의: '+json.dumps(definitions,ensure_ascii=False))


def validate(value,binding,expected,hint):
    result=base.validate(value,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION,
        view_meaning='sale_garment_visibility_not_model_body')
    if result.get('schema_pass'):
        holds=reasons(value)
        target=value['target']
        if hint.get('category_l1')=='pants' and target['view']=='whole' and OCCLUDED_WAIST.search(target['description']):
            holds.append('whole_pants_with_explicitly_occluded_waist')
        result['content_holds']+=holds
        if holds:result['publication']='hold'
    return result
