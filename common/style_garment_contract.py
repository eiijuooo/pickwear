"""Separate global garment evidence from independently visible local features."""
import copy
import re
from common import style_target_observation as previous

VERSION='visible-target-features-v13-garment-groups-20261209-r1'
VALIDATION_VERSION='garment-group-visibility-20261209-r1'
GLOBAL_FEATURES=('regular_outline','oversized_outline','straight_work_cut','plain_surface')
WAIST_HIDDEN=re.compile(r'허리.{0,24}(?:가려|덮여|보이지)|(?:상의|셔츠).{0,18}허리.{0,18}(?:가려|덮)',re.I)


def schema():
    base=previous.schema();properties=base['properties']
    local=copy.deepcopy(properties['features'])
    local['properties']={k:v for k,v in local['properties'].items() if k not in GLOBAL_FEATURES}
    local['required']=list(local['properties'])
    whole={'type':['object','null'],'description':'판매 의류의 전체 윤곽과 표면이 보일 때만 object. 잘림/가림/접사는 null.',
        'properties':{k:{'type':'string','enum':['present','absent','unobservable']} for k in GLOBAL_FEATURES},
        'required':list(GLOBAL_FEATURES),'additionalProperties':False}
    return {'type':'object','required':['target','whole_garment','local_features','evidence'],
        'additionalProperties':False,'properties':{'target':properties['target'],
        'whole_garment':whole,'local_features':local,'evidence':properties['evidence']}}


def prompt(hint):
    return previous.prompt(hint)+(
        '\n최종 출력 계약: features 한 객체 대신 whole_garment와 local_features로 나눈다. '
        'target.view가 partial/detail이면 whole_garment는 반드시 null. 전체 특징 네 개의 present뿐 아니라 absent도 쓰지 않는다. '
        'whole이면 whole_garment에 regular_outline, oversized_outline, straight_work_cut, plain_surface 네 항목을 쓴다. '
        '나머지 특징은 local_features에 쓴다. null을 쓰더라도 눈에 보이는 포켓/장식/단추/조직은 local_features에 남긴다. '
        '하의의 허리가 상의에 조금이라도 가려진 경우 whole이 아니다. target.description에 가려진 부위를 쓴다. '
        'cargo_pockets와 utility_pockets는 같은 포켓을 두 번 세지 않는다. 카고 포켓이면 cargo_pockets만 present, utility_pockets는 unobservable. '
        '셔츠/티셔츠가 바지 속에 들어가 밑단을 볼 수 없거나 후드집업의 상단만 보이는 사진은 whole_garment=null. '
        '부분 사진에서 큰 그래픽이 보이더라도 plain_surface=absent를 만들지 않는다. 그 항목은 null 묶음에 속한다. '
        'evidence에는 실제 present 항목만, 특징별 하나씩 짧은 한국어 근거를 쓴다. '
        '가격·브랜드·제품명·사진에 없는 앞면과 소재를 근거로 하지 않는다.')


def projection(value):
    if not isinstance(value,dict) or set(value)!={'target','whole_garment','local_features','evidence'}:
        raise ValueError('grouped_fields_invalid')
    local=value['local_features'];whole=value['whole_garment']
    expected=set(previous.base.features())-set(GLOBAL_FEATURES)
    if (not isinstance(local,dict) or set(local)!=expected
        or (whole is not None and (not isinstance(whole,dict) or set(whole)!=set(GLOBAL_FEATURES)))):
        raise ValueError('grouped_features_invalid')
    return {'target':copy.deepcopy(value['target']),'features':{**local,**(whole if whole is not None else
        {k:'unobservable' for k in GLOBAL_FEATURES})},'evidence':copy.deepcopy(value['evidence'])}


def validate(value,binding,expected,hint):
    try:observed=projection(value)
    except ValueError as e:
        return {'schema_pass':False,'valid':False,'publication':'hold','issues':[str(e)],'content_holds':[]}
    result=previous.validate(observed,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION)
    if result.get('schema_pass'):
        target=observed['target'];holds=[]
        if target['view']!='whole' and value['whole_garment'] is not None:holds.append('partial_global_group_overclaim')
        if target['view']=='whole' and value['whole_garment'] is None:holds.append('whole_global_group_missing')
        if hint.get('category_l1')=='pants' and target['view']=='whole' and WAIST_HIDDEN.search(target['description']):
            holds.append('whole_pants_with_explicitly_occluded_waist')
        result['content_holds']+=holds
        if holds:result['publication']='hold'
    return result
