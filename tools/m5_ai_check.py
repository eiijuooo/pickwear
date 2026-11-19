"""New bounded AI round, reusing prior caches/counters without resetting them."""
import sys,json,time
from pathlib import Path
import httpx,redis
import m4_audit_env as env
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m5'
R=redis.Redis(host='127.0.0.1',port=6394,db=15,decode_responses=True)
PREFIX='m4-live-20261116:'
def counts():return {p:int(R.get(PREFIX+'metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
def main():
    action=sys.argv[1]
    if action=='start':
        assert not (DEST/'ai_plan.json').exists()
        env.docker('start','m4-audit-redis')
        before=counts()
        from datetime import datetime,timezone
        daily=int(R.get(PREFIX+'ai:daily:'+datetime.now(timezone.utc).strftime('%Y%m%d')) or 0)
        (DEST/'ai_plan.json').write_text(json.dumps({'before':before,'max_new_actual':5,'conservative_dns_attempt':1,'total_ceiling':6,
            'plan':'1 diagnostic A5; then only evidence-based correction; prioritize A4 search cached A3, onboarding, A5; cache repeats if successful'},indent=2))
        env.PREFIX='m5-ai-'
        extra={'AI_DISABLED':'0','AI_DAILY_LIMIT':str(daily+5),'REDIS_KEY_PREFIX':PREFIX,
               'SEARCH_ENGINE_URL':'http://m5-ai-search:8002','REC_MODELS_URL':'http://rec-models:8003'}
        env.launch('search','pickwear-search-engine',['python','-m','uvicorn','search_engine.app:app','--host','0.0.0.0','--port','8002'],extra=extra)
        env.launch('gateway','pickwear-api-gateway',['python','-m','uvicorn','api_gateway.app:app','--host','0.0.0.0','--port','8000'],'127.0.0.1:8008:8000',extra)
        print(json.dumps(env.ready('http://127.0.0.1:8008/health')['ai_configuration']))
        return
    label=sys.argv[2];target=DEST/('ai_'+label+'.json');assert not target.exists()
    env.ready('http://127.0.0.1:8008/health')
    before=counts();plan=json.loads((DEST/'ai_plan.json').read_text());assert sum(before.values())-sum(plan['before'].values())<5
    old=json.loads((ROOT/'evaluation/reports/m4_live_20261116/requests.json').read_text(encoding='utf-8'))
    item=old['image']['item_id']
    cases={'explain':('/api/explain-results',{'user_id':'m5-ai','item_ids':[item],'context':'이 상품의 색상과 형태를 간결하게 설명해 주세요'}),
           'onboarding':('/api/onboarding',{'user_id':'m5-ai','description':'차분하고 단정한 분위기를 원해요'}),
           'search':('/api/search',{'query':'차분하고 단정한 분위기의 셔츠','top_k':3})}
    path,payload=cases[action]
    with httpx.Client(timeout=12,trust_env=False) as client:
        start=time.perf_counter();response=client.post('http://127.0.0.1:8008'+path,json=payload)
    result={'before':before,'after':counts(),'ms':(time.perf_counter()-start)*1000,'status':response.status_code,'body':response.json()}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('before','after','ms','status')},ensure_ascii=False))
    print(json.dumps(result['body'].get('ai'),ensure_ascii=False))
if __name__=='__main__':main()
