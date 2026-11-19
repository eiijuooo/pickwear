import streamlit as st
import html,re
from dashboard.ui import fetch,table,details,products
from dashboard.presentation import persona_html,status

CONTROL_COLUMNS=2
WEIGHT_COLUMNS=3

def render(personas,defaults,questions):
    st.subheader('추천 · 페르소나')
    legend=[]
    for persona in personas:
        color=persona.get('color','')
        if re.fullmatch(r'#[0-9a-fA-F]{6}',color):legend.append(f"<span style='color:{color}'>● {html.escape(persona['name'])}</span>")
    st.markdown('　'.join(legend),unsafe_allow_html=True)
    st.caption('사용자 취향·추천 캐시·노출·보상을 기록하지 않는 관리 미리보기입니다.')
    with st.expander('최근 클릭 상품 준비'):
        item=st.text_input('상품 ID로 찾기',key='recent-item')
        if st.button('상품 확인'):
            result=fetch('/api/items/'+item)
            if result:st.session_state.setdefault('recent-options',{})[item]=result['item']
        options=st.session_state.get('recent-options',{})
        st.caption('아래 미리보기 결과의 상품도 다음 실행부터 선택할 수 있습니다.')
    with st.form('form-recommend'):
        identity=st.text_input('비교 식별자 (preview_id)',value='dash-preview')
        ratios={};columns=st.columns(CONTROL_COLUMNS)
        for i,p in enumerate(personas):
            with columns[i%CONTROL_COLUMNS]:ratios[p['key']]=st.slider(p['name'],0,100,int(defaults.get(p['key'],0)),key='persona-'+p['key'],help=p.get('description',''))
        st.caption('비율은 서버에서 정규화합니다. PROFILE 기본 혼합과 직접 가중치 덮어쓰기를 구분합니다.')
        direct=st.checkbox('가중치 직접 조절 (미선택 시 페르소나 기본 혼합)')
        weights={};columns=st.columns(WEIGHT_COLUMNS)
        for i,k in enumerate(('personalization_weight','price_weight','diversity_weight','freshness_weight','exploration_weight')):
            with columns[i%WEIGHT_COLUMNS]:weights[k]=st.slider(k,0.0,5.0,1.0,step=.1)
        recent=st.multiselect('최근 클릭 상품',list(options),format_func=lambda k:f"{options[k].get('name',k)} · {k}")
        audience=st.selectbox('대상',['all','men','women']);top_n=st.number_input('추천 수 top_n',1,100,20)
        refresh=st.checkbox('밴딧 스냅샷 명시적으로 갱신')
        submitted=st.form_submit_button('추천 실행')
    if submitted:
        previous=st.session_state.get('preview-body')
        snapshot=previous.get('snapshot',{}).get('snapshot_id') if previous and previous.get('preview_id')==identity else None
        payload=dict(preview_id=identity,persona_scores=ratios,recent_clicks=recent,target_audience=audience,top_n=int(top_n),refresh_snapshot=refresh)
        if snapshot:payload['snapshot_id']=snapshot
        if direct:payload.update(weights)
        with st.spinner('기존 추천 계산으로 미리보기 중…'):
            st.session_state['preview-body']=fetch('/api/admin/recommend-preview',payload,'POST')
    body=st.session_state.get('preview-body')
    if body:
        st.markdown('### 추천 결과')
        st.markdown(persona_html(personas,body.get('persona_scores',{})),unsafe_allow_html=True)
        st.caption('서버가 정규화한 적용 비율입니다. 점수와 정렬은 서버 응답을 사용합니다.')
        table({'applied_weights':body['applied_weights'],'snapshot':body['snapshot'],'comparison':body['comparison']})
        products(body['recommendations'],body['catalog_version'])
        st.session_state.setdefault('recent-options',{}).update({r['item_id']:r for r in body['recommendations']})
        st.caption('rank_score는 R3 원점수, final_score는 표시값입니다. R4/탐색 삽입이 실제 배치 순서에 관여하며 모든 분해 값은 상세에 있습니다.')
        details(body,'추천 점수·후보 근거·trace')
    else:st.info('아직 실행한 미리보기가 없습니다.')
    st.markdown('### 온보딩 규칙 · 최종 비교')
    with st.form('form-onboarding'):
        selections={};columns=st.columns(CONTROL_COLUMNS)
        for i,(key,values) in enumerate(questions.items()):
            with columns[i%CONTROL_COLUMNS]:selections[key]=st.selectbox(key,list(values),key='compare-'+key)
        target=st.selectbox('비교 대상',['all','men','women'],key='compare-target')
        desc=st.text_input('취향 문장',value='실용적인 기본 옷')
        allow=st.checkbox('기존 조건에 해당할 때만 A4 사용',value=False)
        run=st.form_submit_button('규칙·최종 점수 비교 실행')
    if run:
        with st.spinner('분석 중…'):
            st.session_state['compare-body']=fetch('/api/admin/onboarding-compare',dict(user_id='dash-compare',target_audience=target,description=desc,allow_ai=allow,**selections),'POST')
    compare=st.session_state.get('compare-body')
    if compare:
        status(compare.get('ai_status'))
        table([{'페르소나':p['name'],'규칙':compare['rule_scores'][p['key']],'최종':compare['final_scores'][p['key']]} for p in personas])
        table({'키워드 일치':compare['keyword_hits'],'AI 상태':compare['ai_status'],'분석 출처':compare['source'],'호출':compare['ai']})
        details(compare,'온보딩 상세')
    else:st.info('비교 실행 전입니다. 화면 갱신만으로 AI를 호출하지 않습니다.')
    cat=fetch('/api/admin/catalog')
    if cat:
        st.markdown('### 대표 상품 · 규칙 해당 수');table(cat['representatives']);table(cat['rule_hits'])
        st.caption(cat['representative_definition']);st.caption(cat['rule_hits_scope'])
    with st.expander('페르소나 설명·표현 색상·규칙 원본'):table(personas)
