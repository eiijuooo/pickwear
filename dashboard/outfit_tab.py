import streamlit as st
from uuid import uuid4
from dashboard.ui import fetch,client,table,details,products,cards
from dashboard.outfit_state import install,seen_key,add_seen
from dashboard.presentation import scores

def render():
    st.subheader('예산 코디')
    st.caption('dash- 접두사의 검수 사용자만 사용합니다. 일반 사용자 취향과 분리하며 코디·교체는 AI 호출 0회입니다.')
    with st.form('form-outfit'):
        user=st.text_input('검수 사용자',value='dash-outfit')
        left,right=st.columns(2)
        with left:
            budget=st.number_input('예산(원)',min_value=1,value=200000,step=10000)
            season=st.selectbox('계절',['선택 없음','spring','summer','fall','winter'])
            count=st.number_input('요청 세트 수',1,5,3)
        with right:
            outer=st.selectbox('아우터',['auto','yes','no']);anchor=st.text_input('고정 상품 ID',value='')
        run=st.form_submit_button('코디 생성')
    if run:
        if not user.startswith('dash-'):st.error('관리 검수 사용자는 dash- 접두사를 사용하세요.');return
        payload=dict(user_id=user,budget=int(budget),include_outer=outer,set_count=int(count))
        if season!='선택 없음':payload['season']=season
        if anchor:payload['anchor_item_id']=anchor
        with st.spinner('예산과 고정 조건 확인 중…'):result=fetch('/api/budget-set',payload,'POST')
        # Even empty/shortfall output replaces the old board: latest pool and board stay aligned.
        install(st.session_state,result,payload)
    body=st.session_state.get('outfit')
    if not body:
        if 'outfit_input' in st.session_state:st.error('직전 코디 요청이 실패했습니다. 위 오류 내용을 확인하세요.')
        else:st.info('코디 실행 전입니다.')
        return
    groups=body.get('sets',[]);payload=st.session_state['outfit_input']
    cards({'요청 세트':payload.get('set_count',3),'반환 세트':len(groups),'예산':f"{payload['budget']:,}원"})
    if body.get('budget_shortfall'):st.warning('고정 상품과 필수 슬롯을 채우기에는 예산이 부족합니다.');table(body['budget_shortfall'])
    if not groups:st.info('조건을 만족하는 세트가 없습니다. 예산·계절·대상을 확인하세요.');details(body,'코디 상세');return
    index=st.selectbox('확인·교체할 세트',list(range(len(groups))),format_func=lambda i:f'세트 {i+1}')
    group=groups[index]
    if group:
        parts=group[0]
        cards({'세트 합계':f"{parts['set_total_price']:,}원",'세트 점수':parts.get('set_score')})
        scores({label:parts.get(key) for key,label in [('item_mean_score','상품 점수'),('compatibility_score','어울림'),('query_match_score','검색어 일치'),('budget_fit_score','예산 적합')]})
        st.caption('세트 점수·분해는 기존 코디 API 계산값입니다.')
    products(group,body['catalog_version'],label=f'세트 {index+1}')
    details(body,'코디 전체 세트·점수·trace')
    selected=st.selectbox('고정할 상품',[r['item_id'] for r in group])
    if st.button('이 옷으로 코디 (outfit_pick)'):
        event=fetch('/api/events',dict(user_id=payload['user_id'],item_id=selected,event_type='outfit_pick',request_id=body['request_id'],event_id='dash-'+uuid4().hex),'POST')
        if event is None:st.warning('이벤트 저장은 실패했습니다. 독립적인 고정 코디는 계속합니다.')
        new={**payload,'anchor_item_id':selected}
        result=fetch('/api/budget-set',new,'POST');install(st.session_state,result,new);st.rerun()
    slots=[r['slot'] for r in group if not r.get('locked')]
    if not slots:st.info('교체 가능한 슬롯이 없습니다.');return
    slot=st.selectbox('교체 슬롯',slots)
    key=seen_key(st.session_state,index,slot)
    if st.button('슬롯 교체 대안 · 더 보기'):
        request=dict(user_id=payload['user_id'],budget=payload['budget'],item_ids=[r['item_id'] for r in group],swap_slot=slot,
                     exclude_item_ids=st.session_state.get('outfit_seen',{}).get(key,[]))
        if payload.get('season'):request['season']=payload['season']
        result=client().call('/api/outfit/swap',request,'POST')
        st.session_state['swap']={'key':key,**result}
        if result['status']==200:add_seen(st.session_state,index,slot,result['body'].get('alternatives',[]))
    swap=st.session_state.get('swap')
    if swap and swap['key']==key:
        st.caption(f"교체 HTTP {swap['http_ms']:.2f}ms")
        if swap['status']!=200:st.error('교체 요청 실패: '+swap['body'].get('error','미확인'))
        elif not swap['body'].get('alternatives'):st.info('더 이상 교체 대안이 없습니다. 이미 본 상품·현재 세트·예산 조건이 적용됩니다.')
        else:products(swap['body']['alternatives'],body['catalog_version'],label='슬롯 교체 대안')
        details(swap['body'],'교체 금액·점수 변화·trace')
