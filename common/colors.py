"""SPEC 7.6 symmetric color harmony, shared by outfit ranking."""
NEUTRALS=frozenset(('black','gray','white','ivory','beige','navy'))
GROUPS=tuple(map(frozenset,(('brown','khaki','green'),('blue','skyblue'),('wine','pink','purple'),
    ('mint','skyblue'),('yellow','orange','brown'),('red','wine'))))

def harmonizes(first,second):
    return first==second or first in NEUTRALS or second in NEUTRALS or any({first,second}<=group for group in GROUPS)

def color_usable(item,modes):
    return modes['COLOR_MAIN']!='off' and 'color_mismatch' not in item.get('curation_reasons',[])

def item_harmony(first,second,modes):
    return not (color_usable(first,modes) and color_usable(second,modes)) or harmonizes(first['color'],second['color'])
