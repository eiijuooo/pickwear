"""Escaped presentation only; no service scoring, transport or sample data."""
import html
import math
import re
from pathlib import Path
import streamlit as st

ACCENT='#29574c'
PERCENT=100
STATUS={'pass':('통과','good'),'fail':('미달','bad'),'unconfirmed':('미확인','neutral'),
        'unverified':('미검증','warn'),'verified':('검증 완료','good'),'invalid':('자료 형식 오류','bad'),
        'no_samples':('유효 표본 없음','neutral'),'cache':('성공 캐시','good'),
        'executed':('실행','good'),'skipped':('생략','neutral'),'failed_fallback':('실패 후 대체','warn')}
SOURCES={'rule':'규칙','llm':'AI','ai':'AI','index':'벡터 색인','cache':'캐시','store':'저장소','fallback':'대체','skipped':'건너뜀'}
HEADINGS=[('DATA PIPELINE','수집·큐레이션·색인의 실제 기록을 확인합니다.'),
          ('SEARCH EVALUATION','조건 일치 기반 평가입니다. 초안·정식 평가와 미측정을 구분합니다.'),
          ('RECOMMENDATION & PERSONA','취향과 가중치에 따른 실제 추천 근거를 살펴봅니다.'),
          ('OUTFIT PLAYGROUND','예산·고정 상품·슬롯 교체 조건을 확인합니다.'),
          ('QUALITY METRICS','완료된 평가 회차의 범위·분모·실패를 함께 확인합니다.'),
          ('OPERATIONS','관측 구간과 서비스 상태, CT·탐색·밴딧을 확인합니다.')]

def safe(value):return html.escape(str(value),quote=True)

def number(value,digits=3):
    if value is None:return '미확인'
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if not math.isfinite(value):return '미확인'
        return f'{value:,.{digits}f}'.rstrip('0').rstrip('.') if digits else f'{value:,.0f}'
    return str(value)

def badge_html(label,kind='neutral'):
    kind=kind if kind in ('good','warn','bad','neutral') else 'neutral'
    return f'<span class="pw-badge pw-badge-{kind}">{safe(label)}</span>'

def status(value):
    label,kind=STATUS.get(value,(str(value or '미확인'),'neutral'))
    st.markdown(badge_html(label,kind),unsafe_allow_html=True)

def score_html(values):
    return '<div class="pw-score-grid">'+''.join(f'<div class="pw-score">{safe(k)}<strong>{safe(number(v))}</strong></div>' for k,v in values.items())+'</div>'

def scores(values):st.markdown(score_html(values),unsafe_allow_html=True)

def persona_html(personas,ratios):
    rows=[]
    for p in personas:
        value=ratios.get(p['key'])
        color=p.get('color',ACCENT)
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',color):color=ACCENT
        width=max(0,min(PERCENT,value*PERCENT)) if isinstance(value,(int,float)) and math.isfinite(value) else 0
        label=f'{value*PERCENT:.1f}%' if isinstance(value,(int,float)) and math.isfinite(value) else '미확인'
        rows.append(f'<div class="pw-persona"><span>{safe(p["name"])}</span><div class="pw-persona-track"><div class="pw-persona-fill" style="width:{width:.2f}%;background:{color}"></div></div><span class="pw-persona-value">{safe(label)}</span></div>')
    return ''.join(rows)

def page_heading(index):
    title,description=HEADINGS[index]
    st.markdown(f'<div class="pw-eyebrow">{safe(title)}</div>',unsafe_allow_html=True)
    st.caption(description)

def metadata(label,value):
    st.markdown(f'<dl class="pw-meta"><dt>{safe(label)}</dt><dd>{safe("미확인" if value is None else value)}</dd></dl>',unsafe_allow_html=True)

def apply_theme():
    st.markdown('<style>'+Path(__file__).with_name('styles.css').read_text(encoding='utf-8')+'</style>',unsafe_allow_html=True)

def workspace(name,health,observed_at):
    with st.sidebar:
        st.markdown(f'<div class="pw-brand">{safe(name)}<small>관리</small></div><div class="pw-eyebrow">WORKSPACE INFORMATION</div>',unsafe_allow_html=True)
        metadata('카탈로그 버전',health.get('catalog_version') if health else None)
        metadata('상태 조회 시각',observed_at)
        config=health.get('ai_configuration',{}) if health else {}
        mode='OFF' if config.get('ai_disabled') is True else 'ON' if config.get('ai_disabled') is False else '미확인'
        available=bool(health and health.get('status')=='ok')
        st.markdown(badge_html('gateway 응답 확인' if available else 'gateway 확인 필요','good' if available else 'warn'),unsafe_allow_html=True)
        metadata('gateway AI 모드',mode);metadata('생성 모델',config.get('generation_model'))
        if health and health.get('degraded'):st.warning('의존성 확인 필요: '+', '.join(health['degraded']))
        st.button('현재 탭 새로고침',width='stretch')
        st.divider();st.caption('처리 과정의 출처')
        st.markdown('<div class="pw-badges">'+''.join(badge_html(v) for v in dict.fromkeys(SOURCES.values()))+'</div>',unsafe_allow_html=True)
        st.caption('표시 범례입니다. 실제 실행 여부는 각 응답의 trace에서 확인합니다.')
        st.caption('AI ON은 새 요청의 성공·잔여 한도를 보장하지 않습니다. 현재 한도는 운영 탭을 확인하세요.')
    st.markdown('<div class="pw-context">실제 gateway 응답을 표시합니다. 평가 회차·합성 시나리오·관리 시연을 실제 사용자 성과와 구분합니다.</div>',unsafe_allow_html=True)
