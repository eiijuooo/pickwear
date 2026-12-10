"""Additional unchanged-response gates discovered during representative review."""
import re

VERSION = 'visible-evidence-publication-guard-20261209-r1'
REAR = re.compile(r'뒷면|뒷모습|뒤쪽|후면|back\s*(?:view|side)', re.I)
FRONT_FEATURES = ('lapel_tailoring', 'shirt_structure', 'concealed_closure', 'zip_standcollar')
UNSEEN_MATERIAL = re.compile(r'기모감|촉감|보온성|착용감|면\s*소재|울\s*소재|캐시미어\s*소재')


def reasons(value):
    target=value.get('target',{});obs=value.get('features',{})
    description=str(target.get('description',''));holds=[]
    if REAR.search(description):
        for key in FRONT_FEATURES:
            if obs.get(key)=='present':holds.append('rear_view_front_feature_requires_evidence:'+key)
    evidence=' '.join(str(r.get('detail','')) for r in value.get('evidence',[]))
    if UNSEEN_MATERIAL.search(description+' '+evidence):
        holds.append('unverified_material_or_feel_in_observation')
    return holds
