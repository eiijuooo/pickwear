"""Real API AppTest and lazy-tab regression. Not browser acceptance."""
import json
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from common.operator_client import OperatorClient
PATH='/app/dashboard/streamlit_app.py'
def main():
    calls=[];original=OperatorClient.call
    def observed(client,path,*args,**kwargs):
        calls.append(path);return original(client,path,*args,**kwargs)
    result={'browser_verified':False}
    with patch.object(OperatorClient,'call',observed):
        at=AppTest.from_file(PATH,default_timeout=90).run()
        assert not at.exception and len(at.tabs)==9
        result['initial_calls']=list(calls)
        assert not any('/reports/' in p or p.endswith('/catalog') for p in calls)
        labels=[t.label for t in at.tabs];result['tabs']=labels
        active=0
        def run():
            # AppTest 1.55 has no Tab.select and omits dynamic tab state.
            # Supply the actual registered string widget protocol explicitly.
            ws=at._tree.get_widget_states()
            key=at.session_state._state._key_id_mapper.get_id_from_key('active_tab')
            widget=ws.widgets.add();widget.id=key;widget.string_value=labels[active]
            at._run(ws);assert not at.exception
        def select(i):
            nonlocal active
            active=i;run()
        select(1);at.slider[0].set_value(50)
        next(b for b in at.button if b.label=='추천 실행').click();run()
        assert not at.exception
        result['recommendations']=len(at.session_state.rec['recommendations'])
        result['rec_scores_trace']=bool(at.session_state.rec['trace'] and at.session_state.rec['recommendations'][0]['score_components'])
        select(2);next(b for b in at.button if b.label=='코디 생성').click();run()
        assert not at.exception;result['sets']=len(at.session_state.outfit['sets'])
        next(b for b in at.button if b.label=='이 옷으로 코디 (outfit_pick)').click();run()
        assert not at.exception;result['fixed']=[[r['item_id'] for r in g if r.get('locked')] for g in at.session_state.outfit['sets']]
        assert all(result['fixed'])
        next(b for b in at.button if b.label=='슬롯 교체 대안').click();run()
        assert not at.exception;result['swap_count']=len(at.session_state.swap['body']['alternatives'])
        select(3);next(b for b in at.button if b.label=='규칙 온보딩 분석').click();run()
        assert not at.exception;result['onboarding_source']=at.session_state.onboarding['source']
        for i in range(4,9):select(i)
        result['all_tab_execution_exceptions']=[]
    for status in (401,404,503):
        def failed(*args,**kwargs):return {'status':status,'body':{'error':'test_failure','value':None},'http_ms':0}
        with patch.object(OperatorClient,'call',failed):
            at=AppTest.from_file(PATH,default_timeout=30).run()
            assert not at.exception and at.error
            at.session_state.active_tab=labels[4];at.run()
            assert not at.exception and at.error
    result['error_states']=[401,404,503]
    print('M7_FOLLOWUP_RESULT '+json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
