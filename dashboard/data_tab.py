import streamlit as st
from dashboard.ui import fetch,table,cards,details,products
from dashboard.presentation import status

def render():
    st.subheader('데이터 파이프라인')
    body=fetch('/api/admin/catalog')
    if not body:return
    counts=body['counts'];cards({'전체 상품':counts.get('all_items'),'서비스 상품':counts.get('service_items'),'서비스 벡터':counts.get('index_items')})
    for name,value in body.get('vector_coverage',{}).items():
        percent=value['value'];st.markdown(f"**{name} 벡터 보유율** · "+(f'{percent:.2%}' if percent is not None else '미확인'))
        st.caption(f"{value['vector_count']} / {value['item_count']} · {value['scope']}")
        if value.get('warning'):st.warning('벡터 보유율 50% 미만')
    st.markdown('#### S1~S8 처리 기록');table(body.get('stages',body['manifest']['stages']))
    st.caption('전환율은 해당 단계 내부 in/out입니다. 서로 다른 상품·이미지·벡터 집합의 전 단계 대비 생존율이 아닙니다.')
    table(body['curation_status']);st.bar_chart(body['reasons']);st.caption(body['reason_semantics'])
    st.markdown('#### 사람 검증');status(body['human_error_rate'].get('status'));table(body['human_error_rate'])
    if body['human_error_rate']['status']!='verified':st.info('사람 검증이 완료되지 않았습니다. 승인된 속성별 검증 자료가 필요합니다.')
    st.markdown('#### 검토 필요 상품')
    page=st.number_input('페이지 (20개씩)',min_value=1,max_value=max(1,(body['flagged_total']+19)//20),value=1,step=1)
    result=fetch('/api/admin/catalog/flagged',{'page':int(page)})
    if result:products(result['items'],body['catalog_version']);details(result,'검토 목록 상세')
    st.info('규칙 큐레이션에는 오탐·누락이 있을 수 있습니다. 사람 검증 오류율과 과거 임베딩 모델의 의미적 호환성은 별도 확인 대상입니다. 최종 이미지 실패 상품은 서비스에서 제외됩니다.')
    details(body,'파이프라인 전체 상세')
