"""Attribute-scoped observations. Partial views never imply whole-garment absence."""
import re

CONTRACT = 'visible-target-features-v10-local-evidence-20261209-r1'
VALIDATOR = 'attribute-visibility-guard-20261209-r1'
PROJECTION = 'v10-unchanged-target-features-local-evidence'
MAX_DESCRIPTION = 180
MAX_EVIDENCE = 100
STATES = ('present','absent','unobservable')
TARGET_STATES = ('identified','ambiguous','not_visible')
KINDS = ('tshirt','sweat_hoodie','shirt_blouse','knit','jacket_coat','pants','other','uncertain')
VIEWS = ('whole','partial','detail')
TARGET_FIELDS = ('status','kind','view','outline_visible','surface_visible','closure_visible','description')
SILHOUETTE = ('regular_outline','oversized_outline','straight_work_cut')
UPPER_ONLY = ('tshirt_structure','shirt_structure','lapel_tailoring','zip_standcollar','rounded_collar','sweat_structure')
CONTRADICTIONS = (('plain_surface','large_graphic'),('regular_outline','oversized_outline'),('knit_structure','sweat_structure'))
SMALL_MARK = re.compile(r'작은|작게|소형|조그만|small|tiny|tag',re.I)
ADJUSTMENT = re.compile(r'조절|허리끈|드로[우]?스트링|drawstring|waist\s*tie',re.I)
ORDINARY_FLY = re.compile(r'플라이|일반.{0,5}(?:지퍼|여밈)|fly',re.I)


def features():
    from common.style_policy import policy
    definition=policy()
    used={v for s in definition['styles'] for v in s['strong']+s['support']+s['counter']} | set(definition.get('observation_only',[]))
    return {k:v for k,v in definition['features'].items() if k in used}


def schema():
    target={
        'status':{'type':'string','enum':list(TARGET_STATES)},
        'kind':{'type':'string','enum':list(KINDS)},
        'view':{'type':'string','enum':list(VIEWS)},
        **{k:{'type':'boolean'} for k in ('outline_visible','surface_visible','closure_visible')},
        'description':{'type':'string','maxLength':MAX_DESCRIPTION}}
    observed={k:{'type':'string','enum':list(STATES)} for k in features()}
    evidence={'type':'object','properties':{'feature':{'type':'string','enum':list(observed)},
        'detail':{'type':'string','maxLength':MAX_EVIDENCE}},'required':['feature','detail'],'additionalProperties':False}
    return {'type':'object','required':['target','features','evidence'],'additionalProperties':False,
        'properties':{'target':{'type':'object','properties':target,'required':list(target),'additionalProperties':False},
        'features':{'type':'object','properties':observed,'required':list(observed),'additionalProperties':False},
        'evidence':{'type':'array','items':evidence,'maxItems':len(observed)}}}


def validate(value,binding,expected,hint):
    from common.style_policy import calculate
    result={'schema_pass':False,'valid':False,'publication':'hold','issues':[],
        'content_holds':[],'human_status':'unreviewed','observation_contract':CONTRACT,
        'validation_version':VALIDATOR,'visual_accuracy':'not_automatically_verifiable'}
    if not isinstance(value,dict) or set(value)!={'target','features','evidence'}:
        return result | {'issues':['attribute_contract_fields']}
    t,obs,evidence=value['target'],value['features'],value['evidence']
    if (not isinstance(t,dict) or set(t)!=set(TARGET_FIELDS) or t.get('status') not in TARGET_STATES
        or t.get('kind') not in KINDS or t.get('view') not in VIEWS
        or any(type(t.get(k)) is not bool for k in ('outline_visible','surface_visible','closure_visible'))
        or not isinstance(t.get('description'),str) or not t['description'].strip() or len(t['description'])>MAX_DESCRIPTION
        or not isinstance(obs,dict) or set(obs)!=set(features()) or any(v not in STATES for v in obs.values())
        or not isinstance(evidence,list) or len(evidence)>len(obs)):
        return result | {'issues':['attribute_contract_values']}
    notes={}
    for row in evidence:
        if (not isinstance(row,dict) or set(row)!={'feature','detail'} or row['feature'] not in obs
            or row['feature'] in notes or not isinstance(row['detail'],str)
            or not row['detail'].strip() or len(row['detail'])>MAX_EVIDENCE):
            return result | {'issues':['attribute_evidence_contract']}
        notes[row['feature']]=row['detail']
    issues=[];holds=[];present={k for k,v in obs.items() if v=='present'}
    if binding!=expected:issues.append('identity_binding_mismatch')
    if set(notes)!=present:issues.append('present_evidence_missing_or_extra')
    for a,b in CONTRADICTIONS:
        if a in present and b in present:issues.append('contradiction:'+a+':'+b)
    if {'cargo_pockets','utility_pockets'}<=present:issues.append('duplicate_pocket_evidence')
    if t['status']!='identified' or t['kind']=='uncertain':
        holds.append('target_not_identified')
        if any(v!='unobservable' for v in obs.values()):issues.append('unidentified_target_features')
    if t['view']!='whole' and t['outline_visible']:issues.append('partial_view_outline_overclaim')
    if not t['outline_visible']:
        issues += ['visibility_unverified:'+k for k in SILHOUETTE if obs[k]!='unobservable']
    if t['view']!='whole' and obs['plain_surface']!='unobservable':issues.append('partial_plain_surface_overclaim')
    if not t['surface_visible']:
        issues += ['visibility_unverified:'+k for k in ('plain_surface','soft_drape') if obs[k]!='unobservable']
    if not t['closure_visible'] and obs['concealed_closure']!='unobservable':issues.append('visibility_unverified:closure')
    pants=hint.get('category_l1')=='pants'
    if pants!=(t['kind']=='pants') and t['kind']!='uncertain':holds.append('catalog_target_mismatch')
    if pants and present.intersection(UPPER_ONLY):issues.append('target_feature_contamination:upper_on_pants')
    if not pants and 'pressed_line' in present:issues.append('target_feature_contamination:pants_on_upper')
    if t['kind']=='shirt_blouse' and 'tshirt_structure' in present:holds.append('shirt_and_inner_scope_unresolved')
    if hint.get('category_l2')=='플리스/무스탕' and 'denim_structure' in present:holds.append('fleece_denim_conflict')
    if 'large_graphic' in present and SMALL_MARK.search(notes.get('large_graphic','')):
        holds.append('small_mark_not_dominant_graphic')
    if 'bow_detail' in present and ADJUSTMENT.search(notes.get('bow_detail','')):
        holds.append('adjustment_string_not_decorative_bow')
    if pants and 'concealed_closure' in present:
        # Do not convert or erase the response: ordinary flies stay quarantined.
        holds.append('pants_concealed_closure_requires_independent_evidence')
    elif 'concealed_closure' in present and ORDINARY_FLY.search(notes.get('concealed_closure','')):
        holds.append('ordinary_fly_not_concealed_design')
    classification=calculate(obs)
    if classification['state']=='neutral_basic' and not (t['view']=='whole' and t['outline_visible'] and t['surface_visible']):
        holds.append('neutral_evidence_incomplete')
    if t['view']!='whole' and classification['state']!='style_evidence':
        holds.append('partial_insufficient_style_evidence_not_outside_or_neutral')
    if classification['state']=='undeterminable':holds.append('undeterminable')
    result.update(schema_pass=True,valid=not issues,issues=issues,content_holds=holds,
        classification=classification,target_observation=t,
        publication='hold' if issues or holds else 'auto_candidate_pending_policy',
        scope='visible_features_only' if t['view']!='whole' else 'whole_visible_garment',
        catalog_hint_is_visual_evidence=False)
    return result
