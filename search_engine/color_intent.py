"""Conservative color scope. Unknown negation never becomes positive evidence."""
import re

CONTRACT = 'color-intent-v1'
PARTICLE = r'\s*(?:색)?\s*(?:은|는|을|를|이|가)?\s*'
PERMISSION = re.compile('^'+PARTICLE+r'(?:아니어도|아니여도|아니라도|말고도|(?:빼|제외하)지\s*(?:말고|말아(?:요)?|않아도))(?:\s*괜찮(?:아(?:요)?|습니다))?')
EXCLUDE = re.compile('^'+PARTICLE+r'(?:빼고|빼줘(?:요)?|빼주세요|제외(?:하고|해(?:줘(?:요)?|주세요)?|한)?|말고|아닌)(?![가-힣])')
UNCERTAIN = re.compile('^'+PARTICLE+r'(?:빼|제외|아니|아닌|싫|원하지|말고)[^,.!?\n]*')
COORDINATE = re.compile(r'^\s*(?:과|와|랑|하고|,|/|또는)\s*$')


def classify(raw, found):
    found = sorted(set(found))
    included, excluded, notices, spans = [], [], [], []
    decisions = []
    for start,end,color,_ in found:
        tail = raw[end:]
        mode, match = 'include', None
        for kind, pattern in (('color_optional',PERMISSION),('exclude',EXCLUDE),('color_scope_unresolved',UNCERTAIN)):
            match=pattern.match(tail)
            if match:
                mode=kind
                break
        decisions.append([start,end,color,mode,end+(match.end() if match else 0)])
    # "검정과 카키는 빼고": the same explicit predicate scopes both colors.
    for i in range(len(decisions)-2,-1,-1):
        a,b=decisions[i],decisions[i+1]
        if a[3]=='include' and b[3]!='include' and COORDINATE.fullmatch(raw[a[1]:b[0]]):
            a[3],a[4]=b[3],b[4]
    for start,end,color,mode,scope_end in decisions:
        if mode=='include': included.append(color)
        elif mode=='exclude': excluded.append(color)
        else:
            notices.append({'reason':mode,'color':color,'expression':raw[start:scope_end].strip()})
        spans.append((start,end if mode=='color_scope_unresolved' else scope_end,'colors' if mode=='include' else 'color_scope'))
    included,excluded=list(dict.fromkeys(included)),list(dict.fromkeys(excluded))
    conflicts=sorted(set(included)&set(excluded))
    return {'colors':included,'excluded_colors':excluded,'color_notices':notices,
            'condition_conflicts':[{'reason':'color_inclusion_exclusion_conflict','colors':conflicts}] if conflicts else []},spans
