"""Typed evidence contract. Reject missing labels; never fill them with zero."""
import json
from copy import deepcopy
from jsonschema import Draft202012Validator
from .paths import POLICY, read

MAX_NOTE = 180
MAX_EVIDENCE = 24
MAX_REFS = 8
PROHIBITED_CLAIMS = ('전문 운동용', '군용 목적', '착용감이 좋', '보온성이 좋', '품질이 좋', '카치온 다잉', '친환경')


def obj(properties):
    return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}


def text(enum=None):
    return {'type':'string', **({'enum':enum} if enum is not None else {'maxLength':MAX_NOTE})}


def array(value, maximum=MAX_REFS):
    return {'type':'array','items':value,'maxItems':maximum}


def schema(case):
    p=read(POLICY)
    rating=obj({'degree':{'type':'integer','minimum':0,'maximum':p['scoring']['max_degree']},
                'support':array(text()), 'counter':array(text())})
    observation=obj({'evidence_id':text(), 'item_id':text(case['items']),
        'feature_id':text(list(p['features'])), 'source':text(['image','catalog','both']),
        'visibility':text(['present','absent','unobservable','conflict']),
        'catalog_field':text(), 'catalog_value':text(), 'note':text()})
    side=obj({'target_ids':array(text(case['items'])), 'observations':array(observation,MAX_EVIDENCE),
        'styles':obj({s['key']:deepcopy(rating) for s in p['styles']}), 'state':text(p['states']),
        'unobserved':array(text()), 'conflicts':array(text()), 'reason':text()})
    return obj({'before':side,'after':side}) if case['kind']=='swap' else obj({'item':side})


def provider_schema(case):
    """Keep all required style keys; enforce combinatorial bounds after output.

    Gemini rejected the bounded v2 wire schema before inference (HTTP 400).
    The local contract above remains unchanged and authoritative.
    """
    def reduced(value):
        if isinstance(value,list):return [reduced(v) for v in value]
        if not isinstance(value,dict):return value
        return {k:reduced(v) for k,v in value.items()
                if k not in ('maxLength','maxItems','minimum','maximum')}
    return reduced(schema(case))


def direct_degree(style, observations, policy):
    """No cross-style denominator; identical pocket features count once."""
    present={o['feature_id'] for o in observations
             if o['source'] in ('image','both') and o['visibility']=='present'}
    support=present & set(style['strong']+style['support'])
    counters=present & set(style['counter'])
    families={policy['features'][f]['family'] for f in support}
    if not support:return 0
    if not support & set(style['strong']) or len(families)<policy['scoring']['minimum_families'] or counters:
        return 1
    return min(policy['scoring']['max_degree'], len(families))


def validate_value(value, case, products):
    p=read(POLICY); issues=[]; summaries={}
    structural=list(Draft202012Validator(schema(case)).iter_errors(value))
    if structural:
        return {'valid':False, 'schema_pass':False,
                'issues':['schema:'+('/'.join(map(str,e.absolute_path)) or 'root')+':'+e.validator for e in structural], 'sides':{}}
    for side_name, side in value.items():
        expected=case[side_name] if case['kind']=='swap' else case['items']
        prefix=side_name+':'
        if sorted(side['target_ids'])!=sorted(expected):issues.append(prefix+'target_ids_mismatch')
        obs=side['observations']; ids=[o['evidence_id'] for o in obs]
        if len(ids)!=len(set(ids)):issues.append(prefix+'duplicate_evidence_id')
        identified=[(o['item_id'],o['feature_id']) for o in obs]
        if len(identified)!=len(set(identified)):issues.append(prefix+'duplicate_feature')
        for o in obs:
            if o['item_id'] not in expected:issues.append(prefix+'observation_of_other_side_item')
            if any(term in o['note'] for term in PROHIBITED_CLAIMS):issues.append(prefix+'unsupported_claim')
            if o['source']=='image' and (o['catalog_field'] or o['catalog_value']):
                issues.append(prefix+'image_with_catalog_attribution')
            if o['source'] in ('catalog','both'):
                actual=products[o['item_id']]['model_input'].get(o['catalog_field'])
                rendered=actual if isinstance(actual,str) else json.dumps(actual,ensure_ascii=False)
                if actual is None or rendered!=o['catalog_value']:
                    issues.append(prefix+'catalog_quote_mismatch')
        by_id={o['evidence_id']:o for o in obs}; degrees={}
        for style in p['styles']:
            key=style['key'];rating=side['styles'][key];support=rating['support'];counter=rating['counter']
            if set(support)&set(counter):issues.append(prefix+key+':opposite_evidence')
            if len(set(support+counter))!=len(support+counter):issues.append(prefix+key+':duplicate_ref')
            for refs, allowed, direction in [(support,style['strong']+style['support'],'support'),(counter,style['counter'],'counter')]:
                families=[]
                for ref in refs:
                    o=by_id.get(ref)
                    if not o:issues.append(prefix+key+':unknown_evidence');continue
                    if o['feature_id'] not in allowed:issues.append(prefix+key+':wrong_'+direction+'_direction')
                    if o['visibility']!='present' or o['source']=='catalog':issues.append(prefix+key+':unobserved_or_catalog_only_score')
                    families.append(p['features'][o['feature_id']]['family'])
                if len(families)!=len(set(families)):issues.append(prefix+key+':same_feature_family_counted_twice')
            expected_degree=direct_degree(style, obs, p);degrees[key]=expected_degree
            if expected_degree!=rating['degree']:issues.append(prefix+key+':degree_rule_mismatch')
            valid_support=[by_id[ref] for ref in support if ref in by_id]
            if expected_degree>=p['scoring']['label_threshold'] and len({p['features'][o['feature_id']]['family'] for o in valid_support})<p['scoring']['minimum_families']:
                issues.append(prefix+key+':missing_direct_support')
        positive=[k for k,d in degrees.items() if d>=p['scoring']['label_threshold']]
        if (side['state']=='style_evidence')!=bool(positive):issues.append(prefix+'state_degree_mismatch')
        if side['state']=='neutral_basic' and not any(o['feature_id']=='plain_surface' and o['visibility']=='present' and o['source']!='catalog' for o in obs):
            issues.append(prefix+'neutral_without_visible_basis')
        if side['conflicts'] and not any(o['visibility']=='conflict' for o in obs):issues.append(prefix+'untyped_conflict')
        summaries[side_name]={'calculated_degrees':degrees,'provisional_labels':positive,
                              'state':side['state'],'scope_ids':expected}
    return {'valid':not issues,'schema_pass':True,'issues':sorted(set(issues)), 'sides':summaries}
