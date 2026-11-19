import streamlit as st
import pandas as pd
from dashboard.ui import report,table,details,cards
from dashboard.presentation import status

MATRIX_LOW=.5
MATRIX_HIGH=.8

def matrix_color(value):
    if pd.isna(value):return 'background-color:#f6f6f4;color:#56615d'
    if value>=MATRIX_HIGH:return 'background-color:#29574c;color:white'
    if value>=MATRIX_LOW:return 'background-color:#d7e7df;color:#24473e'
    return 'background-color:#edf2ed;color:#24473e'

def metric_rows(value,path=''):
    rows=[]
    if isinstance(value,dict):
        if 'value' in value and ('status' in value or 'denominator' in value):
            rows.append({'지표':path,**value})
        else:
            for key,child in value.items():
                if key not in ('results','cases','raw','bandit_before','bandit_after','persona_records','conditions'):
                    rows.extend(metric_rows(child,path+'.'+key if path else key))
    return rows

def search():
    st.subheader('조건 일치 기반 검색 평가')
    st.info('사진의 시각적 품질이나 실제 사용자 선호 정확도가 아닙니다. 지연 결과는 지표 탭에서 확인합니다.')
    body=report('search')
    if not body:return
    value=body['report'];table({k:value.get(k) for k in ('dataset_status','reviewed_count','formal_accuracy','mrr_scope','field_mapping')})
    for mode in ('vector','keyword','hybrid'):
        st.markdown('#### '+mode);table(value.get(mode))
    st.caption('MRR: 첫 AND 조건 일치 순위의 역수 평균. HitRate@10: 상위10에 조건 일치가 있는 질의 비율.')
    st.warning('초안 결과는 정식 정확도가 아닙니다. 질의 벡터가 없으면 미측정으로 유지합니다.')
    details(body,'검색 조건·질의·실패·원시 측정 상세')

def metrics():
    st.subheader('추천·코디 지표')
    st.caption('동일 완료 M6 묶음의 과거 측정입니다. 현재 운영 실측이나 실제 선호 정확도가 아닙니다.')
    round_id=None
    for name in ('recommendation','outfit','latency'):
        body=report(name)
        if not body:continue
        if round_id is not None and round_id!=body['run_id']:
            st.error('조회 중 완료 회차가 변경됐습니다. 새로고침 후 같은 묶음을 확인하세요.');return
        round_id=body['run_id'];value=body['report'];st.markdown('#### '+name)
        if name=='latency':
            table({k:v for k,v in value.items() if k!='conditions'})
            for key,condition in value.get('conditions',{}).items():st.write(key);table(condition)
        else:
            if name=='recommendation':
                st.caption('Coverage 공식 분모=전체 상품, 서비스 분모는 참고값. 반응도=상위20의 1−Jaccard, 자기 자신·중복 쌍 제외.')
                named={'Coverage@50 (전체)':value.get('coverage_all',{}),'다양성@10':value.get('diversity_at_10',{}),'페르소나 반응도':value.get('persona_response',{})}
                cards({k:round(v['value'],4) if v.get('value') is not None else None for k,v in named.items()})
                for label,metric in named.items():
                    st.caption(label);status(metric.get('status','unconfirmed'))
                response=value.get('persona_response',{});pairs=response.get('pairs',[])
                keys=list(dict.fromkeys(k for pair in pairs for k in (pair['left'],pair['right'])))
                matrix=pd.DataFrame(index=keys,columns=keys,dtype=float)
                for pair in pairs:
                    matrix.loc[pair['left'],pair['right']]=pair['value'];matrix.loc[pair['right'],pair['left']]=pair['value']
                st.dataframe(matrix.style.format('{:.2f}',na_rep='—').map(matrix_color),width='stretch')
                st.caption('대각선은 비교 대상이 아닙니다. 색 농도는 표시용이며 1−Jaccard와 합격 판정을 바꾸지 않습니다.');table(response)
            else:table({k:value.get(k) for k in ('general','fixed','scope','swap_exhausted')})
            table(metric_rows(value))
        details(body,name+' 전체 측정·실행 조건')
    st.markdown('### A/B 비교');body=report('ab')
    if body:
        value=body['report'];table({k:v for k,v in value.items() if k not in ('conditions','bandit_before','bandit_after')})
        for name,condition in value.get('conditions',{}).items():
            st.markdown('#### '+name);table({k:v for k,v in condition.items() if k not in ('rankings','persona_records')})
        st.caption('합성 시나리오의 통제된 비교입니다. exploration 0은 R5 슬롯만 끄며 R2 후보 탐색을 제거하지 않습니다. 과거 diversity 비교는 별도 설정으로 표시합니다.')
        details(body,'A/B 전체 설정·결과')
