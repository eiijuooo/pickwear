import streamlit as st
from dashboard.ui import fetch,table,cards,details,products

def render():
    st.subheader('운영 · CT / 라이브 / 탐색')
    st.button('라이브 새로고침')
    ct=fetch('/api/admin/ct')
    if ct:
        cards({'CT 이벤트':ct.get('event_count'),'CT 논리 버전':ct.get('model_version'),'보존 경보':len(ct.get('alerts',[]))})
        table({k:v for k,v in ct.items() if k not in ('alerts','trace')});table(ct.get('alerts',[]))
        st.caption('CT 버전은 catalog_version/학습 모델과 다릅니다. 목록 크기는 보존 경보 수이며 전체 장애 수가 아닙니다.');details(ct,'CT 상세')
    body=fetch('/api/admin/stats')
    if body:
        st.markdown('### 라이브 관측');cards({'이벤트':body['event_total'],'전체 HTTP 요청':body['requests'],'공급자 시도':sum(body['ai_calls'].values())})
        for label,key in [('이벤트 유형','events'),('경로별 지연','latency'),('AI 공급자 시도','ai_calls'),('AI 실패','ai_failures'),('AI 캐시','ai_cache_hits'),('캐시 적중률','cache_hit_rate'),('공급자 실패율','ai_failure_rate'),('누적 요청당 AI','ai_calls_per_request'),('새 관측 구간 · 단계별 fallback','observation'),('서비스 AI 상태','ai_modes'),('사용 원장 / 한도','ai_usage')]:
            st.markdown('#### '+label);table(body.get(key))
        st.caption('합성·관리 요청도 포함됩니다. 관측 시작 미상과 없는 카운터는 상세에 표시하며 새 구간과 누적 지표를 혼합하지 않습니다.')
        details(body,'운영 관측 전체 상세')
    recent=fetch('/api/admin/events/recent')
    if recent:st.markdown('### 최근 이벤트');table(recent['events']);details(recent,'이벤트 상세')
    bandit=fetch('/api/admin/bandit/top')
    if bandit:
        st.markdown('### 탐색 · 밴딧')
        for name in ('by_impressions','by_clicks'):
            st.markdown('#### '+name);products(bandit[name],bandit['catalog_version'],limit=8)
        st.caption('노출·클릭·보상·UCB는 서버 계산값입니다. item_count는 밴딧 키 수이며 전체 상품 수가 아닙니다.');details(bandit,'밴딧 상세')
