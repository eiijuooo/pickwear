"""The existing 19700 hub now shows real staged evidence, at most twelve cards."""
import hashlib
import json
from common.style_policy import policy, calculate
from .paths import ROOT, PRIOR, OUT as OLD, read
from .release_label import OUT

ROLES = [('4294836', '캐주얼·스포티 대표'), ('6064496', '스트릿·워크웨어 / 대상 분리'),
    ('1149329', '미니멀 부족 구간 / 주름선은 클래식 근거'), ('865862', '클래식 대표'),
    ('5339819', '워크웨어 / 역사적 맥락 제외'), ('5933939', '로맨틱 대표'),
    ('3487594', '니트·스웨트 / 중립 기본템'), ('3858238', '무지 셔츠 / 미니멀과 중립'),
    ('4265170', '캐주얼·스트릿 혼합'), ('2183513', '스포티·스트릿 경계 / 발행 보류')]
REPRESENTATIVES = ('4294836', '6064496', '865862', '5933939', '1149329', '3487594')


def build():
    p = policy(); names = {s['key']: s['name'] for s in p['styles']}
    artifact = read(OUT/'real-label-candidate.json')
    products = read(PRIOR/'catalog-probe.json')['products']
    audit = {r['item_id']: r for r in read(OUT/'label-audit.json')['records']}
    cards = []
    for key, role in ROLES:
        label = artifact['items'].get(key)
        raw_path = ROOT/audit[key]['raw_path'] if key in audit else OUT/'observations'/(key+'.json')
        raw = read(raw_path); classification = label or calculate(raw['value'])
        present = [k for k,v in (label or {}).get('observations',raw['value']).items() if v=='present']
        core = [p['features'][k]['description'] for k in present if k not in ('plain_surface','regular_outline')][:2]
        product = products[key]
        crop = raw['binding'].get('input_crop')
        image_url = '/release-inputs/'+key+'-target.jpg' if crop and key!='6064496' else '/inputs/'+key+'-target.jpg' if crop else '/images/'+key+'.jpg'
        images = [{'item_id':key,'url':image_url,'name':product['name'],'caption':'대상 관찰 입력'}]
        if key=='6064496':
            images.insert(0,{'item_id':key,'url':'/images/'+key+'.jpg','name':'동일 원본: 위쪽 그래픽은 다른 옷','caption':'원본·대상 혼입 비교'})
        problem = ('작은 로고를 큰 그래픽으로 판정해 보류. 원응답을 고쳐 통과시키지 않았습니다.' if not label
                   else '미니멀 직접 근거 없음. 주름선만으로 미니멀을 붙이지 않습니다.' if key=='1149329'
                   else '특정 스타일 근거가 부족한 중립 기본템. 판정 불가와 다릅니다.' if classification['state']=='neutral_basic'
                   else '격리 적재 후보 · 사람 검수 및 발행 승인 전')
        cards.append({'id':key,'role':role,'images':images,
            'labels':[names[k] for k in classification['labels']] or ['중립 기본템'],
            'evidence':core or ['특정 스타일의 강한 구조 근거 없음'],'problem':problem,
            'detail':{'classification':classification,'raw':raw,'original_metadata':product,
                'automatic_validation':'passed','publication':'candidate' if label else 'hold',
                'human_status':'unreviewed'}})
    http = read(OUT/'http-review.json') if (OUT/'http-review.json').exists() else {'checks':[],'responses':{}}
    responses = http['responses']
    if 'swap' in responses and 'outfit' in responses:
        board = responses['outfit']['response']; swap = responses['swap']['response']
        rows = next(rows for rows in board['sets'] if any(r['slot']=='top' for r in rows))
        old = next(r for r in rows if r['slot']=='top')
        for n, alt in enumerate(swap['alternatives'][:2]):
            cards.append({'id':'real-style-swap-'+str(n),'role':'새 스타일 API · 상의 교체 대안 '+str(n+1),
                'images':[{'item_id':r['item_id'],'url':'/release-images/'+r['item_id']+'.jpg',
                    'name':r['name'],'caption':'기존 구성' if r is old else '교체 대안'} for r in [old,alt]],
                'labels':[names[s] for s in board['applied_style']['style_ids']],
                'evidence':[f"고정 5339819 · {old['set_total_price']:,} → {alt['set_total_price']:,}원",
                    f"상의 차액 {alt['delta_price']:+,}원 · 예산 {board['budget']:,}원"],
                'problem':'실제 새 스타일 API가 반환한 대안. 상품 사진 비교이며 착장 사진·사람의 착용 선택이 아닙니다.',
                'detail':{'board_request_id':board['request_id'],'swap_request_id':swap['request_id'],
                    'applied_style':board['applied_style'],'before':rows,'after_top':alt}})
    for card in cards:
        card['release_representative'] = card['id'] in REPRESENTATIVES
        card['evidence_sha256']=hashlib.sha256(json.dumps(card['detail'],sort_keys=True).encode()).hexdigest()
    assert len(cards)<=12
    def checks(name):
        return read(OUT/(name+'.json')).get('checks',[]) if (OUT/(name+'.json')).exists() else []
    return {'cards':cards,'policy':p['version'],'scope':'9 real AI label candidates; not published; zero human-reviewed',
        'usage':read(OUT/'usage.json'),'automatic':{'http':http['checks'],'browser':checks('browser'),
            'browser-context':checks('browser-boundaries'),'artifact':checks('artifact-runtime')},
        'images':read(OUT/'images.json'),'candidate':'http://127.0.0.1:19701/',
        'completion':read(OUT/'deployment-manifest.json') if (OUT/'deployment-manifest.json').exists() else None,
        'human_review_budget':'1명 · 최대12카드 · 5–10분',
        'notes':['발행 0개 / 격리 AI 후보 9개. 미니멀 직접 근거 0개, 나머지 상품은 스타일 미지원.',
            '두 스타일 OR는 하나의 직접 근거 우대이며 혼합 코디·균등 노출을 보장하지 않습니다.',
            '역사적 시험 라벨73·브라우저34 근거와 이번 실제 라벨 연결 검수는 별도입니다.',
            '정확도·구매·착용 의향은 사람 평가 전 미측정.']}
