"""Update the existing hub, preserving unchanged observation fingerprints."""
import hashlib
import json
from .paths import ROOT,read
from .final_baseline import OUT
from .release_review import REPRESENTATIVES


def enhance(data):
    # Same images + same rules retain exactly the previous human review identity.
    if not (OUT/'http.json').exists():return data
    cards=data['cards']
    original_order={c['id']:i for i,c in enumerate(cards)}
    cards.sort(key=lambda c:(0 if c['id'] in REPRESENTATIVES else 1,
        REPRESENTATIVES.index(c['id']) if c['id'] in REPRESENTATIVES else original_order[c['id']]))
    before=read(OUT/'negative-http-before.json')['responses']['exclude']['response']
    after=read(OUT/'http.json')['responses']['exclude']['response']
    samples=[]
    for side,result,base in [('수정 전',before,'release-images'),('수정 후',after,'final-images')]:
        for item in result['similarity_results'][:2]:
            samples.append({'item_id':item['item_id'],'url':'/'+base+'/'+item['item_id']+'.jpg',
                'name':item['name'],'caption':side+' · 등록 색 '+item['color']})
    detail={'input':'카키는 빼고 주말에 편하게 입을 바지','before_request_id':before['request_id'],
        'after_request_id':after['request_id'],'before_parsed':before['parsed_query'],'after_parsed':after['parsed_query'],
        'before_top5':before['similarity_results'][:5],'after_top5':after['similarity_results'][:5],
        'scope':'actual isolated photo cache + rule fallback, supplier zero; not new A4 success'}
    card={'id':'negative-color-result','role':'색 제외 · 의도 역전 수정','images':samples,
        'labels':['카키 제외 · 등록된 주 색상 기준'],'evidence':['수정 전 긍정 카키 → 수정 후 카키 제외 필터',
            '사진 성공 벡터 유지 · 새 공급자 호출 0'],
        'problem':'다른 색이 나오는지와 안내가 결과에 맞는지만 확인해 주세요. 사진의 모든 배색을 판정한 것은 아닙니다.',
        'detail':detail,'evidence_sha256':hashlib.sha256(json.dumps(detail,sort_keys=True).encode()).hexdigest(),
        'release_representative':False}
    data['cards']=[c for c in cards if c['id']!='real-style-swap-1']+[card]
    data['automatic']['final-http']=read(OUT/'http.json')['checks']
    if (OUT/'browser.json').exists():data['automatic']['final-browser']=read(OUT/'browser.json')['checks']
    data['usage_scope']={'labeling_prior_attempts':6,'labeling_new_attempts':0,
        'search_new_embedding':1 if (OUT/'customer-live.json').exists() else 0,
        'search_new_generation':1 if (OUT/'customer-live.json').exists() else 0}
    data['images']=read(OUT/'images.json')
    data['screen_paths']=['/final-screens/settings-390.png','/final-screens/negative-search-1440.png','/final-screens/conflict-390.png','/final-screens/outfit-390.png']
    if (OUT/'deployment-manifest.json').exists():data['completion']=read(OUT/'deployment-manifest.json')
    data['notes']=['대표6개부터 · 나머지는 필요한 경계만. 미선택은 승인하지 않습니다.',
        '발행0 · 관찰후보9(스타일 근거7·중립2) · 보류2183513 · 미니멀 직접 근거0/선택 제한.',
        '미분류는 스타일 부재가 아닙니다. 현재 검색 후보에 직접 근거가 없으면 가산 없음을 안내합니다.',
        '현재 Railway 새 문장 A3/A4 각각1회 성공, 재검색 추가0. 운영 사진 캐시 만료로 새 결합 실검수는 보류.',
        '과거 최초8/9·재검수9/9를 함께 보존. Redis 최초 지연 원인은 미해결입니다.']
    return data
