"""Conservative local evidence; global absence only when the whole garment is seen."""
import copy
from common import style_garment_contract as base

VERSION='visible-target-features-v14-evidence-groups-20261209-r1'
VALIDATION_VERSION='evidence-group-visibility-20261209-r1'


def schema():
    s=base.schema();target=s['properties']['target']
    target['properties'].pop('outline_visible');target['required'].remove('outline_visible')
    for definition in s['properties']['local_features']['properties'].values():
        definition['enum']=['present','unobservable']
    return s


def prompt(hint):
    return base.prompt(hint)+(
        '\n이번 출력에서는 outline_visible 필드를 출력하지 않는다. whole_garment가 있고 target.view=whole일 때만 서버가 전체 윤곽 관찰로 계산한다. '
        'local_features는 present 또는 unobservable 두 상태만 사용한다. 보이지 않거나 없는 특징은 관찰 근거가 없다는 unobservable로 기록하며 absence 판정을 만들지 않는다. '
        'whole_garment 안 네 특징만 전체가 보일 때 present/absent/unobservable 세 상태를 사용한다. '
        'null인 전체 묶음을 채우려고 판매 대상 바깥의 옷이나 보이지 않는 면을 추정하지 않는다.')


def expanded(value):
    if not isinstance(value,dict) or not isinstance(value.get('target'),dict):raise ValueError('evidence_target_invalid')
    if 'outline_visible' in value['target']:raise ValueError('redundant_outline_field')
    result=copy.deepcopy(value)
    result['target']['outline_visible']=value.get('whole_garment') is not None and value['target'].get('view')=='whole'
    if any(v not in ('present','unobservable') for v in value.get('local_features',{}).values()):
        raise ValueError('local_absence_not_requested')
    return result


def projection(value):return base.projection(expanded(value))


def validate(value,binding,expected,hint):
    try:observed=expanded(value)
    except ValueError as e:
        return {'schema_pass':False,'valid':False,'publication':'hold','issues':[str(e)],'content_holds':[]}
    result=base.validate(observed,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION)
    return result
