"""Price-only regression: real three ASGI apps and temporary SQLite; no listeners/Redis/provider."""
import asyncio
import base64
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
import httpx
from common import ai_gateway
from search_engine.engine import SearchEngine
from api_gateway.app import create_app
from tests.member_support import ORIGIN, proxy_headers, account_settings
from tools.thin_top_policy import harness
from tools.two_persona_demo import cache_adapter
from tools.price_label_candidate import (
    ROOT, OUT, SOURCE, ENV_KEYS, read, style_env, ancillary_env,
)

FINAL_IDS = ['5110280', '5678982', '5151471']
CASES = read(ROOT/'output/two-persona-demo-20261203/cases.json')
PHOTO_DIR = ROOT/'output/two-persona-demo-20261203/references'
ANCHORS = {'jiwon':'5678982', 'taehyun':'7319959'}
RESULT = {'at':datetime.now(timezone.utc).isoformat(),
          'scope':'actual gateway/search/rec code via ASGI; one loaded catalog shared; memory Redis adapter; temporary real SQLite; saved successful AI cache replay, not operating HTTPS',
          'provider_calls':0,'checks':[],'responses':[],'modes':{}}
PASSWORD = 'price-only-isolated-test-password'


def check(name, value):
    RESULT['checks'].append({'name':name,'passed':bool(value)})
    assert value, name


def guard(context):
    return {k:context[k] for k in ('preference_mode','policy_version','label_version','target_audience')} | {
        'expected_feature_version':context['feature_version'],'expected_catalog_version':context['catalog_version']}


async def execute(folder, cache):
    cookies = None
    saved = None
    old_snapshot = None
    old_guard = None
    shared_state = None
    member_id = None
    for mode in ('before','candidate'):
        data=SOURCE/'catalog' if mode=='before' else OUT/'price-candidate-data'
        artifacts=SOURCE if mode=='before' else OUT/'price-artifact-candidates'
        suffix='release' if mode=='before' else 'candidate'
        label_path=artifacts/('style-label-'+suffix+'.json')
        document=read(label_path)
        env={**ENV_KEYS, **style_env(label_path,document,'production' if mode=='before' else 'isolated'),
             **ancillary_env(artifacts,suffix), **account_settings(folder),
             'ACCOUNT_AUTH_ENABLED':'1','ACCOUNT_DB_PATH':str(folder/'accounts.sqlite3'),
             'ACCOUNT_ORIGIN':ORIGIN,'OUTFIT_SELECTION_POLICY':'complete-first-v1',
             'STYLE_RANK_BONUS':'0.02','AI_DISABLED':'1'}
        config={'AI_DISABLED':'0','LLM_API_KEY':None,'QUERY_EMBEDDING_MODEL':cache.data['model'],
                'GENERATION_MODEL':cache.data['generation_model']}
        factory=lambda catalog,ai_disabled=True:SearchEngine(catalog,ai=cache,ai_disabled=False)
        with patch.dict(os.environ,env),patch.object(ai_gateway,'configuration',return_value=config),                patch.object(harness,'SNAPSHOT',data),patch.object(harness,'SearchEngine',side_effect=factory):
            svc,old,internal=await harness.create();await old.aclose()
            class Upload:
                def upload(self,body):return 'isolated-memory-photo'
            svc.images=Upload()
            if shared_state is not None:svc.state=shared_state
            client=httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(svc)),base_url=ORIGIN,
                                     headers={**proxy_headers(), 'X-Catalog-Guard':'1'},cookies=cookies)
            async def call(name,path,payload=None,status=200):
                started=time.perf_counter()
                response=await client.get(path) if payload is None else await client.post(path,json=payload)
                body=response.json()
                safe={k:v for k,v in (payload or {}).items() if k not in ('image_base64','password')}
                if payload and payload.get('image_base64'):safe['image_present']=True
                RESULT['responses'].append({'phase':mode,'name':name,'path':path,'status':response.status_code,
                    'ms':round((time.perf_counter()-started)*1000,2),'input':safe,'body':body})
                check(mode+'/'+name+'/status',response.status_code==status)
                check(mode+'/'+name+'/envelope',all(k in body for k in ('trace','request_id','catalog_version')))
                check(mode+'/'+name+'/no-provider',body.get('ai',{}).get('provider_calls',0)==0)
                return body
            try:
                await client.get('/api/account/me')
                if mode=='before':
                    response=await client.post('/api/account/register',json={'username':'price_review_only','password':PASSWORD})
                    check('temporary_sqlite_member_registered',response.status_code==200)
                    member=response.json()['member'];member_id=member['id']
                else:
                    response=await client.get('/api/account/me');member=response.json()['member']
                    check('same_temporary_account_after_catalog_change',member['id']==member_id)
                client.headers['X-CSRF-Token']=member['csrf']
                if mode=='candidate':
                    await call('old-catalog-query-blocked','/api/personalized-search',
                               {'user_id':member_id,**old_guard,'query':'바지'},409)
                    _,version=svc.members.profile(member_id)
                    await call('restore-saved-target','/api/style-profile',{'user_id':member_id,
                        'target_audience':'women','style_ids':['classic'],'expected_feature_version':version,
                        'policy_version':svc.styles.version,'label_version':svc.styles.label_version})
                    detail=(await call('old-save-preserved','/api/closet/'+saved))['outfit']
                    check('saved_snapshot_retained',detail['snapshot']==old_snapshot)
                    check('current_price_separate_from_saved',any(
                        x['item_id']=='5151471' and x['current_price']==74890 and x['price_changed']
                        for x in detail['current']['items']))
                    edited=await call('saved-edit-current-price','/api/closet/'+saved+'/edit',{})
                    rows=edited['sets'][0]
                    check('same_saved_items_new_prices', [x['item_id'] for x in rows]==FINAL_IDS and
                          sum(x['price'] for x in rows)==157690 and rows[0]['set_total_price']==157690)
                    check('saved_edit_keeps_fixed_bottom_and_outer',
                          any(x['item_id']=='5678982' and x['locked'] for x in rows) and
                          any(x['item_id']=='5151471' for x in rows))
                    RESULT['saved_transition']={'before_total':old_snapshot['total'],'after_edit_total':157690,
                         'remaining':42310,'ids':FINAL_IDS,'snapshot_unchanged':True,
                         'availability_limit':'5110280 retailer sold out; eligibility not changed by this price-only test'}
                results={}
                for key,case in CASES.items():
                    _,version=svc.members.profile(member_id)
                    selected=await call(key+'/profile','/api/style-profile',{'user_id':member_id,
                        'target_audience':case['target'],'style_ids':[case['style']],
                        'expected_feature_version':version,'policy_version':svc.styles.version,
                        'label_version':svc.styles.label_version})
                    base={'user_id':member_id,**guard(selected['applied_style'])}
                    query={'query':case['query'],'image_base64':base64.b64encode((PHOTO_DIR/case['file']).read_bytes()).decode()}
                    search=await call(key+'/combined','/api/personalized-search',{**base,**query,'top_k':30})
                    rows=search['similarity_results']
                    check(mode+'/'+key+'/same-strict-conditions',bool(rows) and all(
                          x['color']=='black' and x['price']<=60000 for x in rows))
                    check(mode+'/'+key+'/two-cached-vectors',any(
                          t.get('stage')=='Q4' and len(t.get('vector_inputs',[]))==2 for t in search['trace']))
                    check(mode+'/'+key+'/no-blocked-search',not set(svc.catalog.eligibility_blocked)&{x['item_id'] for x in rows})
                    season='fall' if case['season']=='autumn' else case['season']
                    params={**base,'anchor_item_id':ANCHORS[key],'budget':case['budget'],
                            'season':season,'include_outer':case['outer']}
                    board=await call(key+'/board','/api/budget-set',params)
                    check(mode+'/'+key+'/board-present',bool(board['sets']))
                    current=board['sets'][0];initial=copy.deepcopy(current);seen=[];alternatives=[]
                    kept=[x for x in current if x['slot']!='top']
                    check(mode+'/'+key+'/fixed-and-budget',any(x['item_id']==ANCHORS[key] and x['locked'] for x in current)
                          and sum(x['price'] for x in current)==current[0]['set_total_price']<=case['budget'])
                    for n in range(2):
                        previous=next(x for x in current if x['slot']=='top')
                        swap=await call(key+'/swap'+str(n+1),'/api/outfit/swap',{**base,
                            'budget':case['budget'],'season':season,'item_ids':[x['item_id'] for x in current],
                            'swap_slot':'top','outfit_request_id':board['request_id'],'limit':15,
                            'exclude_item_ids':seen,'top_requirement':'thin_long_sleeve' if key=='jiwon' else None})
                        options=swap['alternatives']
                        check(mode+'/'+key+'/alternatives'+str(n),bool(options))
                        check(mode+'/'+key+'/money'+str(n),all(
                              x['price']==svc.catalog.items[x['item_id']]['price'] and
                              x['set_total_price']==sum(k['price'] for k in kept)+x['price']<=case['budget'] and
                              x['delta_price']==x['price']-previous['price'] and
                              x['item_id'] not in {k['item_id'] for k in current} for x in options))
                        if key=='jiwon':check(mode+'/thin'+str(n),all(x['sleeve']=='long' and x['thickness']=='thin' for x in options))
                        alternatives.append(options[0]);seen.extend(x['item_id'] for x in options)
                        current=[options[0] if x['slot']=='top' else x for x in current]
                    if mode=='before' and key=='jiwon':
                        recorded=await call('save-known-demo-price-fixture','/api/closet',{
                            'name':'가격 전환 격리 검수','idempotency_key':'price-catalog-transition-test',
                            'outfit_request_id':board['request_id'],'item_ids':FINAL_IDS,'top_requirement':'thin_long_sleeve'})
                        saved=recorded['outfit']['id'];old_snapshot=copy.deepcopy(recorded['outfit']['snapshot'])
                        check('old_saved_demo_total',old_snapshot['total']==162720)
                    results[key]={'search_top5':[{'item_id':x['item_id'],'name':x['name'],'price':x['price']} for x in rows[:5]],
                                  'initial':initial,'first_and_second_alternative':alternatives,'final':current}
                    old_guard=guard(selected['applied_style']) if mode=='before' else old_guard
                changed=await call('changed-item','/api/items/5151471')
                check(mode+'/item-price',changed['item']['price']==(79920 if mode=='before' else 74890))
                check(mode+'/policy-preserved',svc.styles.version=='style-v2-20261130-r2' and svc.styles.bonus==.02)
                RESULT['modes'][mode]={'catalog':svc.catalog.version,'labels':len(svc.styles.labels),'cases':results}
                cookies=client.cookies;shared_state=svc.state
            finally:
                await client.aclose();await internal.client.aclose()


def main():
    destination=OUT/'price-candidate-asgi.json'
    if destination.exists():raise ValueError('existing_result_preserved')
    cache_adapter.OUT=ROOT/'output/two-persona-demo-20261203'
    cache=cache_adapter.CachedOnlyAI()
    try:
        with tempfile.TemporaryDirectory(prefix='price-candidate-',dir=ROOT/'tmp') as folder:
            asyncio.run(execute(Path(folder),cache))
        RESULT['passed']=all(x['passed'] for x in RESULT['checks'])
    except Exception as error:
        RESULT['passed']=False;RESULT['error_type']=type(error).__name__;RESULT['error']=str(error)
        raise
    finally:
        with destination.open('x',encoding='utf8') as handle:json.dump(RESULT,handle,ensure_ascii=False,indent=2)
        print(json.dumps({'file':str(destination),'checks':len(RESULT['checks']),
                          'passed':RESULT.get('passed',False),'new_provider_calls':0},ensure_ascii=False))


if __name__=='__main__':main()
