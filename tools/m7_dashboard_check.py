"""Streamlit execution harness, explicitly NOT a browser acceptance result."""
import json
from pathlib import Path
from streamlit.testing.v1 import AppTest

def main():
    at=AppTest.from_file('/app/dashboard/streamlit_app.py',default_timeout=90).run()
    result={'kind':'Streamlit AppTest; browser NOT verified','tabs':[t.label for t in at.tabs],
            'initial_exceptions':[e.message for e in at.exception]}
    assert len(at.tabs)==9 and not at.exception
    at.slider[0].set_value(50)
    next(b for b in at.button if b.label=='추천 실행').click().run()
    result['recommend_exceptions']=[e.message for e in at.exception]
    result['recommend_count']=len(at.session_state['rec']['recommendations'])
    assert not at.exception and result['recommend_count']>0
    next(b for b in at.button if b.label=='코디 생성').click().run()
    result['outfit_exceptions']=[e.message for e in at.exception]
    result['sets']=len(at.session_state['outfit']['sets']);assert result['sets']>0 and not at.exception
    next(b for b in at.button if b.label=='이 옷으로 코디 (outfit_pick)').click().run()
    result['anchor']=at.session_state['outfit'].get('anchor_item_id')
    result['fixed_locked']=[[r['item_id'] for r in g if r.get('locked')] for g in at.session_state['outfit']['sets']]
    assert all(result['fixed_locked']) and not at.exception
    next(b for b in at.button if b.label=='슬롯 교체 대안').click().run()
    result['swap_count']=len(at.session_state['swap']['body'].get('alternatives',[]))
    result['swap_http_ms']=at.session_state['swap']['http_ms'];assert not at.exception
    next(b for b in at.button if b.label=='규칙 온보딩 분석').click().run()
    result['onboarding_source']=at.session_state['onboarding']['source'];assert not at.exception
    print('M7_RESULT '+json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
