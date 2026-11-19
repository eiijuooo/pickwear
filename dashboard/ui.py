"""Gateway-only presentation. All service scores come from API responses."""
import json
import hashlib
import streamlit as st
from common.operator_client import OperatorClient
from dashboard.presentation import scores,number,SOURCES

PRODUCT_COLUMNS=4
TRACE_COLUMNS={'stage':'단계','name':'이름','in':'입력','out':'출력','ms':'시간 (ms)','source':'출처','status':'상태'}

@st.cache_resource
def client():return OperatorClient()

def fetch(path,payload=None,method='GET'):
    result=client().call(path,payload,method)
    if result['status']!=200:
        st.error(f"요청 실패 ({result['status']}): {result['body'].get('error','응답 오류')}")
        details(result['body'],'오류 상세');return None
    return result['body']

def flat(value,prefix=''):
    if isinstance(value,dict):
        if not value:yield {'항목':prefix,'값':'빈 객체'}
        for k,v in value.items():yield from flat(v,f'{prefix}.{k}' if prefix else str(k))
    elif isinstance(value,list):
        if not value:yield {'항목':prefix,'값':'빈 목록'}
        for i,v in enumerate(value):yield from flat(v,f'{prefix}[{i}]')
    else:yield {'항목':prefix,'값':'미확인 / 해당 없음' if value is None else str(value)}

def table(value):
    if value is None:st.info('자료 없음 · 원천 자료 또는 완료된 실행이 필요합니다.');return
    if isinstance(value,list) and all(isinstance(v,dict) for v in value):
        if not value:st.info('정상 빈 결과');return
        rows=[{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()} for row in value]
        st.dataframe(rows,width='stretch',hide_index=True)
    else:
        rows=list(flat(value))
        if len(rows)>250:
            identity=hashlib.sha256(json.dumps(value,ensure_ascii=False,default=str).encode()).hexdigest()[:12]
            page=st.number_input('상세 페이지 (250행)',1,(len(rows)+249)//250,1,key='detail-page-'+identity)
            rows=rows[(page-1)*250:page*250]
        st.dataframe(rows,width='stretch',hide_index=True)

def details(body,label='처리 과정 · 상세 정보'):
    if body is None:return
    st.caption(f"카탈로그 {body.get('catalog_version','미확인')} · 요청 {body.get('request_id','미확인')}")
    if body.get('degraded'):st.warning('대체 동작 / 확인 필요: '+', '.join(body['degraded']))
    with st.expander(label):
        if 'trace' in body:
            st.caption('단계별 실제 시간입니다. 중첩·병렬 시간을 합산하지 않습니다.')
            rows=[{label:(number(row.get(key),2) if key=='ms' else SOURCES.get(row.get(key),row.get(key)) if key=='source' else row.get(key)) for key,label in TRACE_COLUMNS.items()} for row in body['trace']]
            table(rows)
            with st.expander('trace 추가 필드 전체'):table(body['trace'])
        keys=[k for k in body if k!='trace']
        if keys:
            chosen=st.selectbox('상세 항목',keys,key='details-select-'+label)
            table(body[chosen])
        data=json.dumps(body,ensure_ascii=False,indent=2)
        st.download_button('응답 원본 다운로드',data,file_name='response.json',mime='application/json',
                           key='download-'+label+'-'+str(body.get('request_id',hash(data))))

def cards(values):
    cols=st.columns(len(values))
    for col,(label,value) in zip(cols,values.items()):col.metric(label,number(value,0) if isinstance(value,int) else '미확인' if value is None else value)

@st.cache_data(ttl=300,max_entries=512,show_spinner=False)
def image(version,item_id):return client().image(item_id)

def products(rows,version,label='상품',limit=20):
    if not rows:st.info('반환 상품이 없습니다.');return
    st.caption(f'{label} {len(rows):,}개 · 사진은 최대 {limit}개 표시, 전체 필드는 아래 표/상세에 보존')
    for offset in range(0,min(len(rows),limit),PRODUCT_COLUMNS):
        for col,row in zip(st.columns(min(PRODUCT_COLUMNS,len(rows))),rows[offset:min(offset+PRODUCT_COLUMNS,limit)]):
            with col,st.container(border=True):
                body=image(version,row['item_id']) if row.get('image_url') else None
                if body:st.image(body,width='stretch')
                else:st.caption('이미지 없음 / 조회 불가')
                if row.get('brand'):st.caption(row['brand'])
                st.write(row.get('name') or row['item_id'])
                if row.get('price') is not None:st.caption(f"{row['price']:,.0f}원 · {row['item_id']}")
                if row.get('is_exploration'):st.caption('탐색 슬롯')
                if row.get('locked'):st.caption('🔒 고정 상품')
                shown={label:row[key] for key,label in [('rank_score','R3 원점수'),('final_score','표시 점수'),('set_score','세트 점수'),('delta_price','금액 변화 (원)'),('delta_set_score','세트 점수 변화')] if key in row}
                if shown:scores(shown)
                if row.get('curation_reasons'):st.caption('검토 사유 · '+', '.join(row['curation_reasons']))
                url=row.get('product_url')
                if isinstance(url,str) and url.startswith(('https://','http://')):st.link_button('상품 페이지',url)
    with st.expander(label+' 전체 상품·점수 필드'):table(rows)

def report(name):
    body=fetch('/api/admin/reports/'+name)
    if not body:return None
    st.caption(f"회차 {body['run_id']} · 평가 버전 {body['report_catalog_version']} · 현재 {body['catalog_version']} · 완료 {body['metadata'].get('finished_kst','미확인')}")
    st.caption(f"평가 정책 {body['metadata'].get('policy_version','미기록')} · 가중치 {body['metadata'].get('active_weights','미기록')}")
    if not body['same_catalog']:st.warning('평가와 현재 카탈로그가 다릅니다.')
    return body
