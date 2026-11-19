"""UI execution error states; not a substitute for browser verification."""
import json
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from common.operator_client import OperatorClient

def main():
    records=[]
    for status,reason in ((401,'admin_token_required'),(503,'observation_unavailable'),(503,'gateway_unavailable')):
        response={'status':status,'body':{'error':reason,'value':None,'status':'unconfirmed'},'http_ms':0}
        with patch.object(OperatorClient,'call',return_value=response):
            at=AppTest.from_file('/app/dashboard/streamlit_app.py',default_timeout=90).run()
            assert not at.exception and len(at.tabs)==9 and len(at.error)>0
            records.append({'injected_status':status,'reason':reason,'displayed_errors':[e.value for e in at.error],'exceptions':0})
    print('M7_FAULT_RESULT '+json.dumps(records,ensure_ascii=False))
if __name__=='__main__':main()
