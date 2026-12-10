"""Changed r5 paths on real app code/test SQLite; no sockets or operating writes."""
import asyncio
import argparse
import base64
import copy
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import httpx
from common import ai_gateway
from common.catalog_eligibility import blocked
from common.catalog_stages import allowed
from api_gateway.app import create_app
from api_gateway.closet import current_status, validate_items
from api_gateway.member_store import MemberError
from api_gateway.service import GatewayService, Work
from search_engine.engine import SearchEngine
from tools.thin_top_policy import harness
from tools.two_persona_demo import cache_adapter
from tools.price_candidate_regression import guard, CASES, PHOTO_DIR, ANCHORS
from tests.member_support import account_settings, proxy_headers, ORIGIN
from .audit import ROOT, read, save
from .expanded_audit import DEST
from .expanded_candidate import DATA, candidate_env

PASSWORD='isolated-catalog-maintenance-test'
RESULT={'scope':'three real ASGI apps; temporary SQLite; memory Redis; stored successful AI response replay',
        'provider_calls':0,'operating_mutations':0,'real_network_redis_or_browser':False,'checks':[], 'requests':[], 'cases':{}}


def check(name,condition):
    RESULT['checks'].append({'name':name,'passed':bool(condition)});assert condition,name


async def execute(folder,cache):
    env={**candidate_env(),**account_settings(folder),'ACCOUNT_AUTH_ENABLED':'1',
        'ACCOUNT_DB_PATH':str(folder/'accounts.sqlite3'),'ACCOUNT_ORIGIN':ORIGIN,
        'OUTFIT_SELECTION_POLICY':'complete-first-v1','STYLE_RANK_BONUS':'0.02','AI_DISABLED':'1'}
    config={'AI_DISABLED':'0','LLM_API_KEY':None,'QUERY_EMBEDDING_MODEL':cache.data['model'],
            'GENERATION_MODEL':cache.data['generation_model']}
    factory=lambda cat,ai_disabled=True:SearchEngine(cat,ai=cache,ai_disabled=False)
    with patch.dict(os.environ,env),patch.object(ai_gateway,'configuration',return_value=config), \
         patch.object(harness,'SNAPSHOT',DATA),patch.object(harness,'SearchEngine',side_effect=factory):
        svc,old,internal=await harness.create();await old.aclose()
        svc.images=type('Upload',(),{'upload':lambda self,b:'isolated-memory-image'})()
        app=create_app(svc)
        client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,
            headers={**proxy_headers(),'X-Catalog-Guard':'1'})
        async def call(name,path,payload=None,status=200):
            started=time.perf_counter()
            response=await client.get(path) if payload is None else await client.post(path,json=payload)
            body=response.json()
            RESULT['requests'].append({'name':name,'path':path,'status':response.status_code,
                'ms':round((time.perf_counter()-started)*1000,2),'request_id':body.get('request_id'),
                'catalog_version':body.get('catalog_version'),'query_present':bool(payload and payload.get('query')),
                'image_present':bool(payload and payload.get('image_base64')),
                'error_code':body.get('error',{}).get('code') if isinstance(body.get('error'),dict) else body.get('error')})
            check(name+'/status',response.status_code==status)
            check(name+'/envelope',all(k in body for k in ('trace','request_id','catalog_version')))
            return body
        try:
            await client.get('/api/account/me')
            register=await client.post('/api/account/register',json={'username':'expanded_review_only','password':PASSWORD})
            check('temporary_sqlite_registration',register.status_code==200)
            member=register.json()['member'];client.headers['X-CSRF-Token']=member['csrf'];user=member['id']
            # Every new blocked item is tested against stale cache admission without deleting the cache.
            changes=[r for r in map(__import__('json').loads,(DEST/'decisions.jsonl').read_text().splitlines())
                     if r['changed'] and not r['stages']['search']]
            for row in changes:
                k=row['item_id'];key='old-catalog:'+k
                svc.state.set(key,{'results':[{'item_id':k}]},60);work=Work('r5-stale-cache')
                check('stale_cache_blocked/'+k,await GatewayService.cache_get(svc,key,work) is None)
                check('cache_record_preserved/'+k,svc.state.get(key)['results'][0]['item_id']==k)
            record={'snapshot':{'items':[{'item_id':'6017260','name':'과거 보관 상품','price':19900}],'total':19900}}
            before=copy.deepcopy(record);status=current_status(svc,record)
            check('saved_snapshot_exact',record==before and status['snapshot']==before['snapshot'])
            check('saved_exercise_reason',status['current']['items'][0]['eligibility']['reason']=='dedicated_exercise_sale')
            try:validate_items(svc,['6017260'],{})
            except MemberError as e:check('saved_exercise_edit_blocked',e.code=='saved_items_removed_from_outfit_catalog')
            else:check('saved_exercise_edit_blocked',False)
            for persona,case in CASES.items():
                _,version=svc.members.profile(user)
                selected=await call(persona+'/profile','/api/style-profile',{'user_id':user,
                    'target_audience':case['target'],'style_ids':[case['style']],
                    'expected_feature_version':version,'policy_version':svc.styles.version,'label_version':svc.styles.label_version})
                base={'user_id':user,**guard(selected['applied_style'])}
                if persona=='jiwon':
                    for k in ('6017260','5381185','4851403','1685307','5110280'):
                        await call('blocked_anchor/'+k,'/api/budget-set',{**base,'anchor_item_id':k,'budget':200000},409)
                query={**base,'query':case['query'],'image_base64':base64.b64encode((PHOTO_DIR/case['file']).read_bytes()).decode(),'top_k':30}
                search=await call(persona+'/combined','/api/personalized-search',query)
                rows=search['similarity_results']
                check(persona+'/strict_search',rows and all(r['price']<=60000 and r['color']=='black' and allowed(svc.catalog.items[r['item_id']],'search') for r in rows))
                check(persona+'/cached_two_inputs',any(t.get('stage')=='Q4' and len(t.get('vector_inputs',[]))==2 for t in search['trace']))
                season='fall' if case['season']=='autumn' else case['season']
                board=await call(persona+'/board','/api/budget-set',{**base,'anchor_item_id':ANCHORS[persona],
                    'budget':case['budget'],'season':season,'include_outer':case['outer']})
                chosen=0 if persona=='jiwon' else 1
                check(persona+'/requested_set_exists',len(board['sets'])>chosen)
                current=board['sets'][chosen];initial=copy.deepcopy(current);seen=[];swaps=[]
                for number in range(2):
                    kept=[x for x in current if x['slot']!='top'];top=next(x for x in current if x['slot']=='top')
                    reply=await call(persona+'/swap'+str(number+1),'/api/outfit/swap',{**base,'budget':case['budget'],
                        'season':season,'item_ids':[x['item_id'] for x in current],'swap_slot':'top',
                        'outfit_request_id':board['request_id'],'limit':15,'exclude_item_ids':seen,
                        'top_requirement':'thin_long_sleeve' if persona=='jiwon' else None})
                    options=reply['alternatives'];check(persona+'/options'+str(number),bool(options))
                    check(persona+'/swap_eligibility_money'+str(number),all(allowed(svc.catalog.items[x['item_id']],'swap')
                        and x['set_total_price']==sum(v['price'] for v in kept)+x['price']<=case['budget']
                        and x['delta_price']==x['price']-top['price'] for x in options))
                    if persona=='jiwon':check('thin_long_registered/'+str(number),all(x['sleeve']=='long' and x['thickness']=='thin' for x in options))
                    current=[options[0] if x['slot']=='top' else x for x in current];seen.extend(x['item_id'] for x in options)
                    swaps.append(options[0]);check(persona+'/kept_exact'+str(number),[x for x in current if x['slot']!='top']==kept)
                saved=await call(persona+'/save','/api/closet',{'name':'격리 '+persona+' 코디'+str(chosen+1),
                    'idempotency_key':'expanded-catalog-check-'+persona,'outfit_request_id':board['request_id'],
                    'item_ids':[x['item_id'] for x in current],
                    'top_requirement':'thin_long_sleeve' if persona=='jiwon' else None})
                detail=(await call(persona+'/detail','/api/closet/'+saved['outfit']['id']))['outfit']
                check(persona+'/saved_total',detail['snapshot']['total']==sum(x['price'] for x in current))
                RESULT['cases'][persona]={'set_number':chosen+1,'search_top5':rows[:5],'initial':initial,'swaps':swaps,
                    'final':current,'total':sum(x['price'] for x in current),
                    'remaining':case['budget']-sum(x['price'] for x in current),
                    'saved_snapshot':detail['snapshot'],'live_seller_price_verified':False,'human_selection':False}
            pack=SearchEngine(svc.catalog,ai_disabled=True).search({'query':svc.catalog.items['1685307']['name'],'top_k':100})
            check('pack_search_whole_price',any(x['item_id']=='1685307' and x['price']==19900 for x in pack['results']))
            check('fashion_sporty_counterexamples_remain',all(k in svc.catalog.items for k in ('4311929','2359698','5774848','3579885')))
            check('all_blocked_absent_catalog',not set(svc.catalog.items)&set(svc.catalog.eligibility_blocked))
        finally:await client.aclose();await internal.client.aclose()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='changed-path-asgi.json')
    dest=DEST/parser.parse_args().output
    if dest.exists():raise ValueError('existing_regression_preserved')
    cache_adapter.OUT=ROOT/'output/two-persona-demo-20261203';cache=cache_adapter.CachedOnlyAI()
    try:
        with tempfile.TemporaryDirectory(prefix='expanded-audit-',dir=ROOT/'tmp') as path:asyncio.run(execute(Path(path),cache))
        RESULT['passed']=all(x['passed'] for x in RESULT['checks'])
    except Exception as e:RESULT.update(passed=False,error_type=type(e).__name__,error=str(e));raise
    finally:
        save(dest,RESULT);print(__import__('json').dumps({'passed':RESULT.get('passed'),'checks':len(RESULT['checks']),'path':str(dest)}))


if __name__=='__main__':main()
