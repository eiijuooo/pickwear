"""Additional HTTP confirmation of preference-update cache invalidation and metadata."""
import json
from pathlib import Path
from uuid import uuid4
import httpx

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8004'


def main():
    user='contract-'+uuid4().hex
    with httpx.Client(timeout=12,trust_env=False) as client:
        def call(method,path,**kwargs):
            response=client.request(method,BASE+path,**kwargs);assert response.status_code==200
            body=response.json();assert body['request_id'] and body['catalog_version'] and body['trace'];return body
        before=call('GET','/api/recommend',params={'user_id':user,'top_n':5})
        cached=call('GET','/api/recommend',params={'user_id':user,'top_n':5})
        assert cached['cache_hit'] and before['persona_source']=='default'
        payload={'user_id':user,'description':'출근 출근 할인 '+user,'target_audience':'women','fit_pref':'any'}
        onboarding=call('POST','/api/onboarding',json=payload)
        cached_onboarding=call('POST','/api/onboarding',json=payload)
        assert onboarding['persona_scores']['practical']==67 and onboarding['persona_scores']['value']==33
        assert any(t['stage']=='onboarding_cache' and t['status']=='hit' for t in cached_onboarding['trace'])
        selected=call('POST','/api/onboarding/select',json={'user_id':user,'persona_scores':onboarding['persona_scores']})
        after=call('GET','/api/recommend',params={'user_id':user,'top_n':5})
        assert not after['cache_hit'] and after['feature_version']==before['feature_version']+1 and after['persona_source']=='stored'
        assert all(r['gender'] in ('women','unisex') for r in after['recommendations'])
        malformed=client.post(BASE+'/api/onboarding',content='{broken',headers={'Content-Type':'application/json'})
        assert malformed.status_code==422 and {'request_id','catalog_version','trace'}<=malformed.json().keys()
        result={'passed':True,'user':user,'before':before,'cached':cached,'onboarding':onboarding,'cached_onboarding':cached_onboarding,
                'selected':selected,'after':after,'malformed_json':malformed.json()}
        (ROOT/'evaluation/reports/m4_contract_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Preference confirmation invalidated existing cache; target preserved; onboarding cache and error metadata passed')


if __name__=='__main__':main()
