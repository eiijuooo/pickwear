"""Simplify provider grammar only. The strict server validator is unchanged."""
import copy
from . import observation_local as original

VERSION='visible-target-features-v10-local-evidence-20261209-r2'
VALIDATION_VERSION=original.VALIDATION_VERSION
prompt=original.prompt


def schema():
    result=copy.deepcopy(original.schema())
    evidence=result['properties']['evidence']
    evidence.pop('maxItems')
    evidence['items']['properties']['feature']={'type':'string'}
    evidence['items']['properties']['detail']={'type':'string'}
    return result


def validate(value,binding,expected,hint):
    result=original.validate(value,binding,expected,hint)
    result['observation_contract']=VERSION
    return result
