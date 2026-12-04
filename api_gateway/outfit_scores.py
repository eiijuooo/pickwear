"""Pure SPEC7 item/set formulas; no HTTP, Redis or AI."""
from itertools import combinations
from common.colors import color_usable,item_harmony
from search_engine.retrieval import category_match,color_match

RAW_FALLBACK=.12
ITEM_BASE=.35
ITEM_RAW_WEIGHT=.35
ANCHOR_BONUS=.12
COMPLEMENT_BONUS=.08
KIND_BONUS=.10
COLOR_BONUS=.05
SEASON_BONUS=.05
GENDER_BONUS=.03
ANCHOR_FIT_WEIGHT=.15
ITEM_MIN=.05
ITEM_MAX=1.0
SCORE_DIGITS=6
SET_WEIGHTS=(.45,.25,.20,.10)
COMPAT_FALLBACK=.7
QUERY_DEFAULT=.65
BUDGET_PEAK=.85
BUDGET_TAIL=.15
BUDGET_MIN=.7
BUDGET_DROP=.3
SET_MIN=.01
FIT_WEIGHTS=(.5,.3,.2)
UNKNOWN_SIM=.5

def slot(item):return {'top':'top','pants':'bottom','outer':'outer'}[item['category_l1']]
def similarity(first,second,matrix):
    value=matrix.get(first,{}).get(second,matrix.get(second,{}).get(first))
    return None if value is None else min(1.0,max(0.0,float(value)))
def season_overlap(first,second):return bool(set(first.get('season',[])) & set(second.get('season',[])))
def anchor_fit(item,anchor,matrix,modes):
    color=float(item_harmony(item,anchor,modes)) if color_usable(item,modes) and color_usable(anchor,modes) else UNKNOWN_SIM
    vector=similarity(item['item_id'],anchor['item_id'],matrix)
    return FIT_WEIGHTS[0]*color+FIT_WEIGHTS[1]*(UNKNOWN_SIM if vector is None else vector)+FIT_WEIGHTS[2]*season_overlap(item,anchor)
def item_score(item,raw,max_raw,role,parsed,params,modes,anchor=None,matrix=None):
    score=RAW_FALLBACK if raw<=0 else ITEM_BASE+ITEM_RAW_WEIGHT*raw/max_raw
    score+=(ANCHOR_FIT_WEIGHT*anchor_fit(item,anchor,matrix or {},modes) if anchor is not None
            else ANCHOR_BONUS if role=='anchor' else COMPLEMENT_BONUS if role=='complement' else 0)
    score+=KIND_BONUS*category_match(item,parsed,modes)+COLOR_BONUS*color_match(item,parsed,modes)
    score+=SEASON_BONUS*(modes['SEASON']=='soft' and params.get('season') in item.get('season',[]))
    score+=GENDER_BONUS*(modes['GENDER']!='off' and params.get('target_audience')==item['gender'] and item['gender']!='unisex')
    score+=params.get('_style_bonus',{}).get(item['item_id'],0)
    return round(min(ITEM_MAX,max(ITEM_MIN,score)),SCORE_DIGITS)
def set_components(rows,items,budget,parsed,modes,matrix,harmony_lambda=0):
    mean=sum(row['item_score'] for row in rows)/len(rows)
    pairs=list(combinations(rows,2));values=[];colors=[]
    for first,second in pairs:
        a,b=first['item_id'],second['item_id'];value=similarity(a,b,matrix)
        if value is not None:values.append(value)
        if color_usable(items[a],modes) and color_usable(items[b],modes):colors.append(float(item_harmony(items[a],items[b],modes)))
    compatibility=sum(values)/len(values) if values else mean*COMPAT_FALLBACK
    if colors:compatibility=(1-harmony_lambda)*compatibility+harmony_lambda*sum(colors)/len(colors)
    kind=bool((parsed.get('categories_l2') and modes['SUB_CATEGORY']!='off') or (parsed.get('category_l1') and modes['CATEGORY']!='off'))
    color=bool(parsed.get('colors') and modes['COLOR_MAIN']!='off')
    query=[]
    for row in rows:
        item=items[row['item_id']];use_color=color and color_usable(item,modes)
        count=int(kind)+int(use_color)
        query.append((int(kind and category_match(item,parsed,modes))+int(use_color and color_match(item,parsed,modes)))/count if count else QUERY_DEFAULT)
    query_score=sum(query)/len(query)
    total=sum(items[row['item_id']]['price'] for row in rows);usage=min(total/budget,1)
    budget_fit=usage/BUDGET_PEAK if usage<=BUDGET_PEAK else max(BUDGET_MIN,1-(usage-BUDGET_PEAK)/BUDGET_TAIL*BUDGET_DROP)
    score=sum(w*v for w,v in zip(SET_WEIGHTS,(mean,compatibility,query_score,budget_fit)))
    return {'set_score':min(1.0,max(SET_MIN,score)),'item_mean_score':mean,'compatibility_score':compatibility,'query_match_score':query_score,
        'budget_fit_score':budget_fit,'set_total_price':total}
