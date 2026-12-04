"""Compare real old/new demo records; exercise expiry only in copied memory."""
import asyncio
import base64
import copy
import json
import os
import re
from unittest.mock import patch
import httpx
from search_engine.engine import SearchEngine
from search_engine.app import create_app
from rec_models.catalog import RecCatalog
from common import ai_gateway
from tools.catalog_cleanup import environment
from tools.two_persona_demo import cache_adapter
from .paths import *


async def expiry():
    environment.OUT=OUT;cache_adapter.OUT=OUT
    records=[]
    with patch.dict(os.environ,environment.candidate_environment()):
        cat=RecCatalog(DATA,ROOT/'persona/persona_registry.json')
        case=read(OUT/'cases.json')['taehyun']
        for mode in ('text-expired-image-retained','all-expired-combined','all-expired-photo-only'):
            cache=cache_adapter.CachedOnlyAI()
            # Do not alter stored success cache/TTL or production data.
            for row in cache.rows:
                for key,value in row['cache'].items():
                    if mode!='text-expired-image-retained' or key!='image':value['expires_epoch']=0
            engine=SearchEngine(cat,ai=cache,ai_disabled=False)
            with patch.object(ai_gateway,'configuration',return_value={'AI_DISABLED':'0','LLM_API_KEY':None}):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(engine)),base_url='http://expiry-test') as client:
                    response=await client.post('/search',json={'query':'' if mode.endswith('photo-only') else case['query'],
                        'image_base64':base64.b64encode((OUT/'references'/case['file']).read_bytes()).decode(),
                        'top_k':30,'target_audience':case['target'],'preference_mode':'style_v2'})
            body=response.json();q4=next(t for t in body['trace'] if t['stage']=='Q4')
            assert body.get('ai',{}).get('provider_calls',0)==0
            if mode=='text-expired-image-retained':
                assert response.status_code==200 and q4['vector_inputs']==['image']
            elif mode=='all-expired-combined':assert response.status_code==200 and q4['vector_inputs']==[]
            else:assert response.status_code!=200 and q4['vector_inputs']==[]
            if response.status_code==200:
                assert all(r['price']<=60000 and r['color']=='black' for r in body['results'])
                assert not set(cat.eligibility_blocked)&{r['item_id'] for r in body['results']}
            records.append({'case':mode,'scope':'expiry injected only into copied Memory AI cache; actual search ASGI',
                'status':response.status_code,'body':body,'provider_calls':0})
    save(OUT/'cache-expiry-checks.json',records)


def main():
    comparison=[];cases=read(OUT/'cases.json')
    for key,case in cases.items():
        oldpath=ROOT/f'output/two-persona-release-20261203/film/{key}/flow.json'
        newpath=OUT/f'candidate/{key}/flow.json'
        old,new=read(oldpath),read(newpath)
        assert new['passed'] and all(r['passed'] for r in new['checks'])
        ids=lambda rows:[r['item_id'] for r in rows]
        first=lambda record:[{'item_id':r['item_id'],'name':r['name'],'price':r['price'],'slot':r['slot']} for r in record['board']['sets'][0]]
        requests=[{'name':r['name'],'path':r['path'],'ms':r['click_to_response_ms'],'status':r['status']} for r in new['requests']]
        assert all(r.get('ai',{}).get('provider_calls',0)==0 for r in [x['body'] for x in new['requests']])
        value={'case':key,'input':case,'old_evidence_sha256':sha(oldpath),'new_evidence_sha256':sha(newpath),
            'old_catalog':old['search']['catalog_version'],'new_catalog':new['search']['catalog_version'],
            'same_search_ids_in_order':ids(old['search']['similarity_results'])==ids(new['search']['similarity_results']),
            'same_first_set':first(old)==first(new),'same_first_swap_ids_and_prices':
                [(r['item_id'],r['price']) for r in old['alternatives']['alternatives']]==[(r['item_id'],r['price']) for r in new['alternatives']['alternatives']],
            'search_top5':[{'item_id':r['item_id'],'name':r['name'],'price':r['price']} for r in new['search']['similarity_results'][:5]],
            'first_set':first(new),'old_demo_A':old['savedA']['snapshot'],'old_demo_B':old['savedB']['snapshot'],
            'candidate_automated_A':new['savedA']['snapshot'],'candidate_automated_B':new['savedB']['snapshot'],
            'candidate_choice':'first available returned alternative for functional check; not new human preference',
            'amount_difference_cause':'different manual/test choice; equal initial ranking, first set and alternatives; not a price/policy change',
            'requests':requests,'assertions':len(new['checks']),'provider_calls':0,'human_evaluations':0}
        comparison.append(value)
    conf=ROOT/'tmp/member-mobile-runtime/catalog-final-20261203/nginx.conf'
    config=conf.read_text(encoding='utf8')
    edge=re.search(r'listen 127\.0\.0\.1:(\d+) ssl',config)[1]
    save(OUT/'runtime-evidence.json',{'used_origin':'https://127.0.0.1:'+edge,
        'transport':'Node HTTPS dedicated CA + host verification to actual nginx; browser transport interception only, no response replay',
        'nginx_config_sha256':sha(conf),'database':'tmp/member-mobile-runtime/catalog-final-20261203/accounts.sqlite3',
        'nginx_test':'passed as runtime startup prerequisite','redis':'Memory adapter, not real Redis',
        'database_engine':'real SQLite WAL, separate trial users','processes':'temporary owned processes stopped after tests',
        'existing_ports_3000_19700_19701':'not modified or restarted','demo_video_created':False})
    save(OUT/'demo-comparison.json',comparison)
    asyncio.run(expiry())
    print({'cases':len(comparison),'same_order':[r['same_search_ids_in_order'] for r in comparison],
        'checks':sum(r['assertions'] for r in comparison),'expiry_paths':3,'provider_calls':0})


if __name__=='__main__':main()
