"""Observation scope is fixed BEFORE inference; no returned feature is erased."""
import copy
from . import observation_local as original

VERSION='visible-target-features-v11-scoped-20261209-r1'
VALIDATION_VERSION='attribute-visibility-guard-20261209-r2'
MAX_NOTE=80
SCOPE_FEATURES=('regular_outline','oversized_outline','straight_work_cut','plain_surface')


def local_only(job):return job.get('prior_target',{}).get('view') in ('partial','detail')


def prompt(hint,local=False):
    text=original.prompt(hint)
    text+='\n응답의 description과 detail은 반드시 짧은 한국어로, detail은 80자 이하. 한 특징의 근거는 하나만.'
    if local:
        text+='\n이 입력은 이전 자료에서 부분/접사로 기록되었다. 이번 질문은 보이는 국소 특징만 관찰한다. target.view는 이번 관찰 범위 partial 또는 detail, outline_visible=false. 전체 윤곽·전체 무지 여부는 질문하지 않으므로 regular_outline/oversized_outline/straight_work_cut/plain_surface는 unobservable. 실제로 보이는 포켓·조직·장식은 독립적으로 기록한다. 중립·스타일 판단은 하지 않는다.'
    return text


def schema(local=False):
    result=copy.deepcopy(original.schema())
    result['properties']['evidence'].pop('maxItems')
    result['properties']['evidence']['items']['properties']['detail']['maxLength']=MAX_NOTE
    if local:
        target=result['properties']['target']['properties']
        target['view']['enum']=['partial','detail']
        target['outline_visible']={'type':'boolean','enum':[False]}
        for key in SCOPE_FEATURES:result['properties']['features']['properties'][key]['enum']=['unobservable']
    return result


def validate(value,binding,expected,hint):
    result=original.validate(value,binding,expected,hint)
    result.update(observation_contract=VERSION,validation_version=VALIDATION_VERSION,
        view_meaning='requested_observation_scope' if binding.get('local_only') else 'visible_garment_frame')
    if result.get('schema_pass') and binding.get('local_only'):
        if (value['target']['view'] not in ('partial','detail') or value['target']['outline_visible']
            or any(value['features'][k]!='unobservable' for k in SCOPE_FEATURES)):
            result['issues'].append('local_scope_overclaim');result.update(valid=False,publication='hold')
    return result


class Request:
    def __init__(self,job):self.local=job['binding']['local_only']
    def schema(self):return schema(self.local)
    def prompt(self,hint):return prompt(hint,self.local)


def for_job(job):return Request(job)
