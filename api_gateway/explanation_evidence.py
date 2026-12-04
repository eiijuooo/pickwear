"""Only server-returned recommendation evidence may support personal reasons."""
import hashlib
import math
import re
from common.ai_gateway import AIInvalidOutput

EVIDENCE_TTL=3600
UNSUPPORTED_CLAIMS=('신상품','신상','최신','새로 나온','착용감','체형','슬림해','날씬','편안','부드러','통기','신축','소재','실크','핏','잘 어울','완벽','당신에게 딱')
REASON_TEXT={
    'recent_click_similarity':'최근 클릭한 상품과의 유사도 신호가 추천 계산에 반영됐습니다',
    'session_interest_match':'관심 상품 종류와의 일치 신호가 추천 계산에 반영됐습니다',
    'query_intent_match':'선호 조건과의 일치 신호가 추천 계산에 반영됐습니다',
    'cold_start_persona':'기본 취향에 대한 상품 적합도가 추천 계산에 반영됐습니다',
    'fallback_persona':'페르소나 적합도를 기준으로 대체 추천됐습니다',
}

def key(user,reference):
    return 'explanation:evidence:'+hashlib.sha256((user+'\0'+reference).encode()).hexdigest()

def extract(row,persona_source):
    reason=row.get('reason');text=REASON_TEXT.get(reason)
    if not text:return None
    if reason=='recent_click_similarity' and not row.get('matches_recent_click_signal'):return None
    if reason=='session_interest_match' and not row.get('matches_session_interest'):return None
    if reason=='query_intent_match' and not row.get('matches_query_intent'):return None
    components={k:v for k,v in row.get('score_components',{}).items()
                if isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v)}
    return {'code':reason,'statement':text,'calculation':components,'persona_source':persona_source}

def snapshot(rows,version,source):
    return {'catalog_version':version,'items':{r['item_id']:e for r in rows if (e:=extract(r,source))}}

def resolve(saved,version,ids):
    if not isinstance(saved,dict) or saved.get('catalog_version')!=version:return [None for _ in ids]
    return [saved.get('items',{}).get(k) for k in ids]

def validate_sentences(values,items,evidence):
    for sentence,item,reason in zip(values,items,evidence):
        rest=sentence.replace(item['name'],'')
        if any(word in rest for word in UNSUPPORTED_CLAIMS):raise AIInvalidOutput('unsupported_explanation_claim')
        numbers=re.findall(r'\d[\d,]*(?:\.\d+)?',rest)
        if any(n.replace(',','')!=str(item['price']) for n in numbers):raise AIInvalidOutput('unsupported_explanation_number')
        if not reason and any(word in rest for word in ('취향','클릭','관심','선호','추천 계산')):
            raise AIInvalidOutput('missing_recommendation_evidence')
        if len(re.findall(r'[.!?。]+(?:\s|$)',rest))>1:raise AIInvalidOutput('explanation_multiple_sentences')
    return values
