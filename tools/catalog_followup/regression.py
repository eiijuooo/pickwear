"""Changed admission paths: real app code/SQLite, memory Redis, saved AI replay only."""
import asyncio
import base64
import copy
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlencode
import httpx
from common import ai_gateway
from common.catalog_stages import allowed
from api_gateway.app import create_app
from search_engine.engine import SearchEngine
from tests.member_support import ORIGIN, proxy_headers, account_settings
from tools.thin_top_policy import harness
from tools.two_persona_demo import cache_adapter
from tools.price_candidate_regression import guard, CASES, PHOTO_DIR, ANCHORS, FINAL_IDS
from tools.price_label_candidate import ENV_KEYS, style_env, ancillary_env
from .audit import ROOT, OUT, RELEASE, read, save
from .build import DATA, ARTIFACTS

PASSWORD = 'isolated-admission-test-password'
CANDIDATE_EXTRA_ENV = {}
RESULT = {'scope':'real ASGI gateway/search/rec + temporary SQLite; memory Redis; saved successful AI replay',
          'new_provider_calls':0,'real_redis_or_external_https':False,'checks':[], 'responses':[]}


def check(name, value):
    RESULT['checks'].append({'name':name,'passed':bool(value)})
    assert value,name


async def execute(folder, ai):
    cookies=state=member_id=saved=snapshot=old_guard=None
    for mode in ('before','candidate'):
        source=RELEASE if mode=='before' else ARTIFACTS
        suffix='release' if mode=='before' else 'candidate'
        path=source/('style-label-'+suffix+'.json')
        env={**ENV_KEYS,**style_env(path,read(path),'production' if mode=='before' else 'isolated'),
             **ancillary_env(source,suffix),**account_settings(folder),'ACCOUNT_AUTH_ENABLED':'1',
             'ACCOUNT_DB_PATH':str(folder/'accounts.sqlite3'),'ACCOUNT_ORIGIN':ORIGIN,
             'OUTFIT_SELECTION_POLICY':'complete-first-v1','STYLE_RANK_BONUS':'0.02','AI_DISABLED':'1'}
        if mode=='candidate':env.update(CANDIDATE_EXTRA_ENV)
        config={'AI_DISABLED':'0','LLM_API_KEY':None,'QUERY_EMBEDDING_MODEL':ai.data['model'],
                'GENERATION_MODEL':ai.data['generation_model']}
        factory=lambda cat,ai_disabled=True:SearchEngine(cat,ai=ai,ai_disabled=False)
        with patch.dict(os.environ,env),patch.object(ai_gateway,'configuration',return_value=config), \
             patch.object(harness,'SNAPSHOT',RELEASE/'catalog' if mode=='before' else DATA), \
             patch.object(harness,'SearchEngine',side_effect=factory):
            svc,old,internal=await harness.create();await old.aclose()
            svc.images=type('Upload',(),{'upload':lambda self,data:'isolated-memory-photo'})()
            if state is not None:svc.state=state
            client=httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(svc)),base_url=ORIGIN,
                headers={**proxy_headers(),'X-Catalog-Guard':'1'},cookies=cookies)
            async def call(name,path,payload=None,status=200):
                started=time.perf_counter()
                response=await client.get(path) if payload is None else await client.post(path,json=payload)
                body=response.json()
                safe={k:v for k,v in (payload or {}).items() if k not in ('password','image_base64')}
                if payload and payload.get('image_base64'):safe['image_present']=True
                RESULT['responses'].append({'phase':mode,'name':name,'path':path,'status':response.status_code,
                    'ms':round((time.perf_counter()-started)*1000,2),'input':safe,'body':body})
                check(mode+'/'+name+'/status',response.status_code==status)
                check(mode+'/'+name+'/envelope',all(k in body for k in ('trace','request_id','catalog_version')))
                check(mode+'/'+name+'/provider',body.get('ai',{}).get('provider_calls',0)==0)
                return body
            async def profile(key):
                case=CASES[key];_,version=svc.members.profile(member_id)
                selected=await call(key+'/profile','/api/style-profile',{'user_id':member_id,
                    'target_audience':case['target'],'style_ids':[case['style']],
                    'expected_feature_version':version,'policy_version':svc.styles.version,
                    'label_version':svc.styles.label_version})
                return {'user_id':member_id,**guard(selected['applied_style'])}
            try:
                await client.get('/api/account/me')
                if mode=='before':
                    response=await client.post('/api/account/register',json={'username':'admission_only','password':PASSWORD})
                    check('temporary_member_registered',response.status_code==200)
                    member=response.json()['member'];member_id=member['id']
                else:
                    response=await client.get('/api/account/me');member=response.json()['member']
                    check('temporary_account_preserved',member['id']==member_id)
                client.headers['X-CSRF-Token']=member['csrf']
                if mode=='before':
                    base=await profile('jiwon');old_guard=base
                    board=await call('basis','/api/budget-set',{**base,'anchor_item_id':ANCHORS['jiwon'],
                        'budget':200000,'season':'fall','include_outer':'yes'})
                    record=await call('historical-fixture-save','/api/closet',{'name':'격리 보존 검수',
                        'idempotency_key':'admission-history-only','outfit_request_id':board['request_id'],
                        'item_ids':FINAL_IDS,'top_requirement':'thin_long_sleeve'})
                    saved=record['outfit']['id'];snapshot=copy.deepcopy(record['outfit']['snapshot'])
                    check('historical_162720',snapshot['total']==162720)
                else:
                    await call('old_tab_409','/api/personalized-search',{**old_guard,'query':'바지'},409)
                    base=await profile('jiwon')
                    detail=(await call('historical_detail','/api/closet/'+saved))['outfit']
                    check('historical_snapshot_exact',detail['snapshot']==snapshot)
                    check('soldout_edit_unavailable',detail['edit_available'] is False)
                    check('soldout_detail_reason',next(x for x in detail['current']['items'] if x['item_id']=='5110280')['eligibility']['reason']=='temporarily_unavailable')
                    await call('soldout_edit_blocked','/api/closet/'+saved+'/edit',{},409)
                    for anchor in ('1685307','1838936','5110280'):
                        await call('blocked_anchor_'+anchor,'/api/budget-set',{**base,'anchor_item_id':anchor,'budget':200000},409)
                    # Direct search uses existing keyword fallback when this text lacks saved embeddings.
                    raw=SearchEngine(svc.catalog,ai_disabled=True).search({'query':svc.catalog.items['1685307']['name'],'top_k':100})
                    pack=next((x for x in raw['results'] if x['item_id']=='1685307'),None)
                    check('pack_returned_whole_19900',pack and pack['price']==19900 and pack['purchase_unit']['count']==3)
                    RESULT['pack_search']={'mode':raw['search_mode'],'item':pack,'provider_calls':0}
                    await call('pack_wishlist','/api/wishlist/1685307',{})
                    wish=await call('pack_wishlist_read','/api/wishlist/1685307')
                    check('pack_saved_searchable_not_anchor',wish['item']['current']['available'] and
                          not wish['item']['current']['item']['purchase_unit']['outfit_eligible'])
                    rec=await call('basic_recommend','/api/recommend?'+urlencode({**base,'top_n':100}))
                    check('basic_recommend_no_packs_or_soldout',all(allowed(svc.catalog.items[r['item_id']],'recommend') for r in rec['recommendations']))
                    RESULT['cases']={}
                    for key,case in CASES.items():
                        base=await profile(key)
                        query={'query':case['query'],'image_base64':base64.b64encode((PHOTO_DIR/case['file']).read_bytes()).decode()}
                        search=await call(key+'/combined','/api/personalized-search',{**base,**query,'top_k':30})
                        rows=search['similarity_results']
                        check(key+'/strict_black_60000',bool(rows) and all(r['color']=='black' and r['price']<=60000 for r in rows))
                        check(key+'/two_cached_vectors',any(t.get('stage')=='Q4' and len(t.get('vector_inputs',[]))==2 for t in search['trace']))
                        season='fall' if case['season']=='autumn' else case['season']
                        board=await call(key+'/board','/api/budget-set',{**base,'anchor_item_id':ANCHORS[key],
                            'budget':case['budget'],'season':season,'include_outer':case['outer']})
                        current=board['sets'][0];initial=copy.deepcopy(current);seen=[];changes=[]
                        for n in range(2):
                            kept=[r for r in current if r['slot']!='top'];old_top=next(r for r in current if r['slot']=='top')
                            swap=await call(key+'/swap'+str(n+1),'/api/outfit/swap',{**base,
                                'budget':case['budget'],'season':season,'item_ids':[r['item_id'] for r in current],
                                'swap_slot':'top','outfit_request_id':board['request_id'],'limit':15,
                                'exclude_item_ids':seen,'top_requirement':'thin_long_sleeve' if key=='jiwon' else None})
                            options=swap['alternatives'];check(key+'/alternatives'+str(n),bool(options))
                            check(key+'/money_and_admission'+str(n),all(allowed(svc.catalog.items[r['item_id']],'swap') and
                                r['set_total_price']==sum(x['price'] for x in kept)+r['price']<=case['budget'] and
                                r['delta_price']==r['price']-old_top['price'] and r['item_id'] not in {x['item_id'] for x in current} for r in options))
                            if key=='jiwon':check(key+'/thin'+str(n),all(r['sleeve']=='long' and r['thickness']=='thin' for r in options))
                            seen.extend(r['item_id'] for r in options);changes.append(options[0])
                            current=[options[0] if r['slot']=='top' else r for r in current]
                            check(key+'/fixed_retained'+str(n),any(r['item_id']==ANCHORS[key] and r['locked'] for r in current))
                        RESULT['cases'][key]={'search_top5':rows[:5],'initial':initial,'first_second':changes,
                            'final':current,'new_seller_price_or_stock_verified':False,'human_selection':False}
                    check('r2_bonus_V1_preserved',svc.styles.version=='style-v2-20261130-r2' and svc.styles.bonus==.02)
                cookies=client.cookies;state=svc.state
            finally:
                await client.aclose();await internal.client.aclose()


def main(destination=None):
    destination=destination or OUT/'changed-path-asgi.json'
    if destination.exists():raise ValueError('existing_result_preserved')
    cache_adapter.OUT=ROOT/'output/two-persona-demo-20261203'
    cache=cache_adapter.CachedOnlyAI()
    try:
        with tempfile.TemporaryDirectory(prefix='admission-check-',dir=ROOT/'tmp') as directory:
            asyncio.run(execute(Path(directory),cache))
        RESULT['passed']=all(r['passed'] for r in RESULT['checks'])
    except Exception as error:
        RESULT.update(passed=False,error_type=type(error).__name__,error=str(error))
        raise
    finally:
        save(destination,RESULT)
        print(json.dumps({'passed':RESULT.get('passed'),'checks':len(RESULT['checks']),
                          'new_provider_calls':0,'file':str(destination)},ensure_ascii=False))


if __name__=='__main__':main()
