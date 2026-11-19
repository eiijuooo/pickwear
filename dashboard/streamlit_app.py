"""Six management tabs, gateway-only; no automatic AI/evaluation calls."""
import os
from datetime import datetime,timezone
import streamlit as st
from dashboard.ui import fetch,table
from dashboard import data_tab,report_tabs,recommend_tab,outfit_tab,operations_tab
from dashboard.presentation import apply_theme,workspace,page_heading

TABS=['데이터 파이프라인','검색','추천·페르소나','코디','지표','운영']
st.set_page_config(page_title=os.environ.get('APP_NAME','운영 대시보드'),layout='wide')
apply_theme()
health=fetch('/health')
workspace(os.environ.get('APP_NAME','운영 대시보드'),health,datetime.now(timezone.utc).isoformat())
tabs=st.tabs(TABS,key='active_tab',on_change='rerun')
for index,tab in enumerate(tabs):
    if not tab.open:continue
    with tab:
        page_heading(index)
        if index==0:data_tab.render()
        elif index==1:report_tabs.search()
        elif index==2:
            body=fetch('/api/personas')
            if body:recommend_tab.render(body['personas'],body['default_scores'],body.get('questions',{}))
        elif index==3:outfit_tab.render()
        elif index==4:report_tabs.metrics()
        else:operations_tab.render()
