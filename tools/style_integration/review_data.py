"""Twelve bounded review cards. AI and human decisions are separate records."""
from datetime import datetime, timezone
import hashlib
import json
from common.style_policy import policy
from .paths import ROOT, OUT, PRIOR, read, save, sha

CARD_IDS=['4294836','6064496-target-retry','1149329','865862','5339819','2183513','5933939',
          '3487594','6064496','4761289','swap-shirt','swap-layer']
MAX_CARDS=12


def build():
    from .release_label import OUT as RELEASE
    if (RELEASE/'real-label-candidate.json').exists():
        from .release_review import build as release_build
        data=release_build()
        from .final_review import enhance
        data=enhance(data)
        old=read(OUT/'human-reviews.json') if (OUT/'human-reviews.json').exists() else {}
        fingerprints={c['id']:c['evidence_sha256'] for c in data['cards']}
        reviews={k:v for k,v in old.items() if v.get('evidence_sha256')==fingerprints.get(k) and v.get('policy_version')==data['policy']}
        data.update(reviews=reviews,human=human_summary(reviews))
        return data
    products=read(PRIOR/'catalog-probe.json')['products'];definition=policy()
    names={s['key']:s['name'] for s in definition['styles']}
    cards=[]
    notes={'1149329':'허리가 가려져 숨김 여밈은 확인 불가. 주름선과 큰 면의 근거만 검토해 주세요.',
      '3487594':'니트를 스웨트 구조로 읽었습니다. 중립 기본템과 캐주얼의 경계로 보류했습니다.',
      '6064496':'바지가 아닌 함께 입은 상의의 그래픽이 섞였습니다. 원응답 보존 · 자동 발행 차단.',
      '5339819':'사진만으로 역사적 재현을 확인할 수 없어 heritage_detail 근거는 보류합니다.',
      '2183513':'트랙 디자인은 보이나, 넉넉한 윤곽만으로 스트릿도 붙일지 경계입니다.'}
    roles=['캐주얼 대표','스트릿 대표 · 대상 분리','미니멀 경계','클래식 대표','워크웨어 대표',
           '스포티 · 혼합 경계','로맨틱 대표','중립 경계','잘못된 다른 옷 관찰','후면 · 가림 경계']
    for index,key in enumerate(CARD_IDS[:10]):
        item_id=key.split('-')[0];item=products[item_id]
        raw_path=OUT/'observations'/(key+'.json');validation_path=OUT/'validation'/(key+'.json')
        raw=read(raw_path) if raw_path.exists() else None
        validated=read(validation_path) if validation_path.exists() else None
        classification=validated['classification'] if validated else None
        present=[k for k,v in (raw or {}).get('value',{}).items() if v=='present']
        descriptions=[definition['features'][k]['description'] for k in present if k not in ('plain_surface','regular_outline')][:2]
        if not descriptions:descriptions=['후면 사진만으로 앞면의 장식을 확인할 수 없음']
        images=[{'item_id':item_id,'url':'/images/'+item_id+'.jpg','name':item['name'],'price':item['price']}]
        if key.endswith('retry'):images[0]['url']='/inputs/'+item_id+'-target.jpg'
        cards.append({'id':key,'role':roles[index],'images':images,'labels':[names[k] for k in classification['labels']] if classification else ['판정 보류'],
            'evidence':descriptions,'problem':notes.get(key,'') if raw else '기존 후면 표본 재사용 · 새 AI 호출 없음',
            'automatic':{'schema_pass':validated.get('schema_pass') if validated else None,
                'publication':'hold' if key in notes or not raw else 'pending_policy',
                'human':'unreviewed'},'detail':{'validation':validated,'raw':raw,'original_metadata':item}})
    # Reuse recorded real alternatives; no invented swap or combined AI call.
    swaps=[c for c in read(PRIOR/'samples.json')['cases'] if c['kind']=='swap']
    for key,case in zip(CARD_IDS[10:],swaps):
        ids=[case['replaced'],case['replacement']];title='실제 교체 기록 · 고정 '+case['anchor']
        images=[{'item_id':k,'url':'/images/'+k+'.jpg','name':products[k]['name'],'price':products[k]['price']} for k in ids]
        vals=[read(OUT/'validation'/(k+'.json')) if (OUT/'validation'/(k+'.json')).exists() else None for k in ids]
        cards.append({'id':key,'role':title,'images':images,'labels':[[names[s] for s in v['classification']['labels']] if v else ['기존 라벨 보류'] for v in vals],
            'evidence':[f"고정 상품 {case['anchor']} 유지 · 합계 {case['before_total']:,} → {case['after_total']:,}원",f"차액 {case['delta']:+,}원 · 총예산 {case['budget']:,}원"],
            'problem':'기존 실제 교체 응답을 재사용했습니다. 상품 사진 비교이며 실제 착장·새 스타일 코디 성공을 뜻하지 않습니다.',
            'automatic':{'schema_pass':all(v and v['valid'] for v in vals),'publication':'pending_policy','human':'unreviewed'},
            'detail':{'before':vals[0],'after':vals[1],'original_api_record':case}})
    assert len(cards)<=MAX_CARDS
    checks=read(OUT/'http-review.json') if (OUT/'http-review.json').exists() else {}
    reviews=read(OUT/'human-reviews.json') if (OUT/'human-reviews.json').exists() else {}
    extra={name:read(OUT/(name+'.json')).get('checks',[]) for name in ('recovery-review','cached-search','browser','browser-context') if (OUT/(name+'.json')).exists()}
    return {'cards':cards,'policy':definition['version'],'human':human_summary(),'reviews':reviews,
      'usage':read(OUT/'usage.json'),'automatic':{'http':checks.get('checks',[]),**extra,
        'failures':read(OUT/'offline-diagnosis.json')['validator_findings']},
      'candidate':'http://127.0.0.1:19701/','scope':'7 styles, 12 fixed labels only; AI labels not deployed',
      'images':read(OUT/'images.json'),'human_review_budget':'1명 · 12카드 이내 · 5–10분',
      'completion':read(OUT/'completion.json') if (OUT/'completion.json').exists() else None,
      'notes':['관찰 불가/근거 모순은 발행 보류','AI 형식 성공은 정확도나 사람 검수가 아님','확인 안 한 카드는 미검수로 유지']}


def human_summary(records=None):
    if records is None:records=read(OUT/'human-reviews.json') if (OUT/'human-reviews.json').exists() else {}
    values=list(records.values());sessions={}
    history=OUT/'human-review-history.jsonl'
    timed=[json.loads(line)['new'] for line in history.read_text(encoding='utf8').splitlines()] if history.exists() else values
    for r in timed:
        if r.get('card_id') not in records or r.get('evidence_sha256')!=records[r['card_id']].get('evidence_sha256'):continue
        key=(r['reviewer'],r['session_id'])
        sessions[key]=max(sessions.get(key,0),r['active_ms'])
    return {'reviewers':len(set(r['reviewer'] for r in values)),'reviewed':len(values),
        'corrected':sum(r['decision']=='correct' for r in values),'held':sum(r['decision']=='hold' for r in values),
        'active_seconds':round(sum(sessions.values())/1000,1),'unreviewed':MAX_CARDS-len(values)}


def save_reviews(body, qa=False):
    decisions=body.get('decisions',[])
    if not decisions or len(decisions)>MAX_CARDS:raise ValueError('explicit_decisions_required')
    if not body.get('reviewer') or not body.get('session_id'):raise ValueError('reviewer_and_session_required')
    from .release_label import OUT as RELEASE
    from .final_baseline import OUT as FINAL
    store=(FINAL if (FINAL/'http.json').exists() else RELEASE) if qa and (RELEASE/'real-label-candidate.json').exists() else OUT
    target=store/('qa-reviews.json' if qa else 'human-reviews.json')
    records=read(target) if target.exists() else {}
    cards={c['id']:c for c in build()['cards']}
    staged=[]
    for d in decisions:
        if d.get('card_id') not in cards or d.get('decision') not in ('okay','correct','hold'):raise ValueError('invalid_decision')
        if d['decision']=='correct' and not str(d.get('note','')).strip():raise ValueError('correction_note_required')
        card=cards[d['card_id']];fingerprint=hashlib.sha256(json.dumps(card['detail'],sort_keys=True).encode()).hexdigest()
        if card.get('evidence_sha256') and d.get('evidence_sha256')!=fingerprint:raise ValueError('review_card_changed_reload_required')
        value={**d,'reviewer':str(body['reviewer'])[:80],'session_id':str(body['session_id'])[:80],
            'active_ms':min(3600000,max(0,int(body.get('active_ms',0)))),'policy_version':policy()['version'],
            'evidence_sha256':fingerprint,'source':'automation' if qa else 'human',
            'saved_at':datetime.now(timezone.utc).isoformat()}
        staged.append(value)
    history=store/('qa-review-history.jsonl' if qa else 'human-review-history.jsonl')
    with history.open('a',encoding='utf8') as stream:
        for value in staged:
            stream.write(json.dumps({'previous':records.get(value['card_id']),'new':value},ensure_ascii=False)+'\n')
            records[value['card_id']]=value
    save(target,records)
    return {'saved':len(staged),'human':build()['human']}
