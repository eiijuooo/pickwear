"""Small structural contract. Valid JSON is not a verified fashion label."""
from .paths import CRITERIA, read

TEXT = {'type':'string'}
STRINGS = {'type':'array','items':TEXT}


def schema():
    styles = [s['key'] for s in read(CRITERIA)['styles']]
    style = {'type':'object','properties':{
        'key':{'type':'string','enum':styles},
        'degree':{'type':'integer','minimum':0,'maximum':3},
        'support':STRINGS,'counter':STRINGS},
        'required':['key','degree','support','counter'],'additionalProperties':False}
    return {'type':'object','properties':{
        'target_ids':STRINGS,
        'state':{'type':'string','enum':list(read(CRITERIA)['states'])},
        'observations':STRINGS,
        'styles':{'type':'array','items':style},
        'unobserved':STRINGS,
        'conflicts':STRINGS,
        'judgment':TEXT,
        'swap_effect':TEXT},
        'required':['target_ids','state','observations','styles','unobserved','conflicts','judgment','swap_effect'],
        'additionalProperties':False}


def semantic_issues(value, expected_ids):
    policy=read(CRITERIA);issues=[]
    if sorted(value['target_ids']) != sorted(expected_ids):issues.append('target_identity_mismatch')
    expected=[s['key'] for s in policy['styles']]
    if sorted(s['key'] for s in value['styles'])!=sorted(expected):issues.append('missing_or_duplicate_style')
    positive=[s for s in value['styles'] if s['degree']>=policy['label_threshold']]
    if value['state']=='style_evidence' and not positive:issues.append('positive_state_without_direct_label')
    if value['state']!='style_evidence' and positive:issues.append('neutral_outside_unknown_with_direct_label')
    if any(len(s['support'])<2 for s in positive):issues.append('insufficient_distinct_evidence_count')
    return issues
