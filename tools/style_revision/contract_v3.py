"""Feature-first revision: the server, not the model, calculates rule degrees.

All style keys stay required. No original v2 output is rewritten or rescued.
"""
from copy import deepcopy
from jsonschema import Draft202012Validator
from .contract import schema, provider_schema, validate_value, direct_degree
from .paths import POLICY, read

VERSION='style-evidence-contract-v3-feature-first'


def schema_v3(case, wire=False):
    value=deepcopy(provider_schema(case) if wire else schema(case));policy=read(POLICY)
    for side_name,side in value['properties'].items():
        ids=case[side_name] if case['kind']=='swap' else case['items']
        evidence=side['properties']['observations']['items']['properties']
        evidence['evidence_id']={'type':'string','enum':[key+':'+f for key in ids for f in policy['features']]}
        for style in policy['styles']:
            s=side['properties']['styles']['properties'][style['key']]
            del s['properties']['degree'];s['required'].remove('degree')
            for field,allowed in [('support',style['strong']+style['support']),('counter',style['counter'])]:
                s['properties'][field]['items']={'type':'string','enum':[key+':'+f for key in ids for f in allowed]}
    return value


def validate_v3(value,case,products):
    structural=list(Draft202012Validator(schema_v3(case)).iter_errors(value))
    if structural:return {'valid':False,'schema_pass':False,'issues':['schema:'+e.validator for e in structural],'sides':{}}
    calculated=deepcopy(value);policy=read(POLICY)
    for side in calculated.values():
        for style in policy['styles']:
            side['styles'][style['key']]['degree']=direct_degree(style,side['observations'],policy)
    result=validate_value(calculated,case,products)
    result.update(degree_source='server_rule_from_typed_features',server_projection=calculated)
    return result
