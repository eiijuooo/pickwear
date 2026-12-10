"""One observed feature has one evidence field; null means unobservable."""
import copy
import json
from common import style_garment_contract as base
from common import style_evidence_contract as previous

VERSION='visible-target-features-v15-linked-evidence-20261209-r1'
VALIDATION_VERSION='linked-feature-evidence-20261209-r1'
MAX_NOTE=90


def schema():
    s=previous.schema();s['required'].remove('evidence');s['properties'].pop('evidence')
    note={'type':['string','null'],'maxLength':MAX_NOTE,
        'description':'해당 판매 의류에서 직접 확인한 특징이면 짧은 시각 근거. 없거나 가려져 확인 못하면 null.'}
    for group in ('whole_garment','local_features'):
        props=s['properties'][group]['properties']
        for k in props:props[k]=copy.deepcopy(note)
    return s


def prompt(hint):
    definitions={k:v['description'] for k,v in base.previous.base.features().items()}
    return ('사진의 판매 의류 한 벌만 관찰한다. 식별 힌트(시각 증거 아님): '+json.dumps(hint,ensure_ascii=False)+
        '\ntarget은 status/kind/view/surface_visible/closure_visible/description만 반환한다. '
        '모델의 머리나 발이 잘려도 판매 의류 전체가 보일 수 있다. 판매 의류가 목·어깨/허리부터 밑단까지 보이면 whole. '
        '허리가 상의에 조금이라도 가려진 바지, 밑단이 잘리거나 다른 옷에 들어간 상의는 partial. 접사는 detail. '
        '앞면과 뒷면을 구분해 description에 보이는 부위와 가림을 150자 이내로 쓴다. '
        '\n각 특징 값에는 그 특징이 실제로 있을 때만 짧은 한국어 시각 근거(90자 이하)를 적는다. '
        '없거나 가려서 확인할 수 없으면 null. present/absent 같은 상태 단어를 답하지 않는다. 별도 evidence 배열도 만들지 않는다. '
        'whole_garment는 전체 의류가 보일 때만 네 특징의 근거 객체, partial/detail이면 null이다. '
        'local_features는 전체 가시성과 독립적으로 관찰한다. 보이는 국소 특징은 기록하되 전체 윤곽·전체 무지를 추정하지 않는다. '
        '\n같은 포켓을 두 번 세지 않는다: 허벅지 덮개 카고 포켓은 cargo_pockets에만 근거를 쓰고 utility_pockets=null. '
        '작은 로고는 large_graphic=null. 허리 조절끈은 bow_detail=null. 보통 플라이/지퍼 덮개는 concealed_closure=null. '
        '몸판의 편직이 보이면 knit_structure이며 sweat_structure는 null. 후드나 리브만으로 스웨트 몸판을 확정하지 않는다. '
        '바지는 pants이며 상의의 후드·니트·티셔츠·그래픽을 가져오지 않는다. '
        '가격·브랜드·상품명·배경·모델외모는 스타일 근거가 아니다. 보이지 않는 반대편/원단성분/착용감/보온성은 추정하지 않는다. '
        '\n특징 정의: '+json.dumps(definitions,ensure_ascii=False)+
        '\n마지막 확인: 전체가 안 보이면 whole_garment=null. local_features에는 확인한 특징의 근거 또는 null만. '
        '자연 구김을 다림질 주름으로, 빛·그림자를 워싱으로 만들지 않는다. 스타일 이름이나 점수는 반환하지 않는다.')


def projection(value):
    if not isinstance(value,dict) or set(value)!={'target','whole_garment','local_features'}:
        raise ValueError('linked_evidence_fields')
    x=copy.deepcopy(value);notes=[]
    for group in ('whole_garment','local_features'):
        if x[group] is None:continue
        if not isinstance(x[group],dict):raise ValueError('linked_evidence_group')
        for key,note in x[group].items():
            if note is not None and (not isinstance(note,str) or not note.strip() or len(note)>MAX_NOTE
                                    or note in ('present','absent','unobservable')):raise ValueError('linked_evidence_value')
            x[group][key]='present' if note is not None else 'unobservable'
            if note is not None:notes.append({'feature':key,'detail':note})
    x['evidence']=notes
    return previous.projection(x)


def validate(value,binding,expected,hint):
    try:observed=projection(value)
    except ValueError as e:
        return {'schema_pass':False,'valid':False,'publication':'hold','issues':[str(e)],'content_holds':[]}
    # The projection maps explicit evidence to present and null to unknown;
    # it never repairs or drops a contradictory provider claim.
    result=base.previous.validate(observed,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION)
    if result.get('schema_pass'):
        t=observed['target'];holds=[]
        if t['view']!='whole' and value['whole_garment'] is not None:holds.append('partial_global_group_overclaim')
        if t['view']=='whole' and value['whole_garment'] is None:holds.append('whole_global_group_missing')
        if hint.get('category_l1')=='pants' and t['view']=='whole' and base.WAIST_HIDDEN.search(t['description']):
            holds.append('whole_pants_with_explicitly_occluded_waist')
        result['content_holds']+=holds
        if holds:result['publication']='hold'
    return result
