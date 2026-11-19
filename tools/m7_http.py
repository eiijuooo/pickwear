"""Bounded authenticated HTTP audit; never serialize request headers or tokens."""
import json,sys,time
from pathlib import Path
import httpx
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m7'


def main():
    label=sys.argv[1];target=DEST/(label+'.json')
    if target.exists():raise RuntimeError('existing evidence')
    token=dotenv_values(ROOT/'.env').get('ADMIN_TOKEN');result={}
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=20,trust_env=False) as client:
        for name,headers in [('missing',{}),('wrong',{'X-Admin-Token':'wrong-audit-token'})]:
            response=client.get('/api/admin/stats',headers=headers);result[name]={'status':response.status_code,'body':response.json()}
            assert response.status_code==401
        for path in ('stats','events/recent','bandit/top','catalog','ct','reports/recommendation','reports/outfit','reports/search','reports/latency','reports/ab','reports/missing'):
            response=client.get('/api/admin/'+path,headers={'X-Admin-Token':token});body=response.json()
            result[path]={'status':response.status_code,'body':body}
            assert all(k in body for k in ('request_id','catalog_version','trace'))
            assert response.status_code==(404 if path=='reports/missing' else 200) or path=='reports/ab' and response.status_code==404
        result['health']=client.get('/health').json()
        assert result['health']['ai_configuration']['ai_disabled'] is True
    runs={result['reports/'+n]['body']['run_id'] for n in ('recommendation','outfit','search','latency')}
    assert len(runs)==1
    search=result['reports/search']['body']['report']
    assert search['formal_accuracy']['value'] is None and search['vector']['value'] is None
    result['same_m6_run']=list(runs);result['observed_at']=time.time()
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'label':label,'event_total':result['stats']['body']['event_total'],
                     'ai_calls':result['stats']['body']['ai_calls'],'m6_run':list(runs),'ab':result['reports/ab']['status']}))
if __name__=='__main__':main()
