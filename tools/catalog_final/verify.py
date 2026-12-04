"""Full immutable artifact checks and changed exclusion boundaries, no provider."""
import asyncio
import copy
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import pyarrow.parquet as pq
from api_gateway.closet import current_status, validate_items
from api_gateway.member_store import MemberStore, MemberError
from api_gateway import wishlist
from tools.thin_top_policy import harness
from tools.catalog_cleanup import environment, verify as prior
from tools.railway_quality.paths import guard
from .paths import ROOT, OUT, DATA, BASE, VERSION, LIVE, read, save

DELTA_IDS = ('7389753', '7366351')
RESULT = {'scope':'real gateway/search/rec ASGI / Memory Redis / disposable SQLite',
          'checks':[], 'responses':[], 'provider_calls':0}


def check(name, passed, **details):
    RESULT['checks'].append({'name':name, 'passed':bool(passed), **details})
    save(OUT/'verification.json', RESULT)
    assert passed, name


async def run():
    with patch.object(harness,'SNAPSHOT',DATA):
        svc, client, internal = await harness.create()
    cat = svc.catalog
    prior.OUT, prior.DATA, prior.BASE, prior.NEW_VERSION = OUT, DATA, BASE, VERSION
    prior.RESULT, prior.check = RESULT, check
    prior.structural(cat)
    try:
        async def call(name,path,payload,expected=200,method='POST'):
            response = await (client.get(path,params=payload) if method=='GET' else client.post(path,json=payload))
            body = response.json()
            RESULT['responses'].append({'name':name,'path':path,'input':payload,'status':response.status_code,'body':body})
            check(name+'/status',response.status_code==expected,actual=response.status_code)
            check(name+'/envelope',all(k in body for k in ('trace','request_id','catalog_version')))
            check(name+'/no-blocked-id',not set(cat.eligibility_blocked)&{r['item_id'] for r in prior.all_rows(body)})
            return body
        user='fcfd0001-0000-4000-8000-000000000001'
        saved=await harness.select(svc,client,user,'women',['classic'])
        base={'user_id':user,**guard(saved['applied_style'])}
        for text in ('레깅스','타이즈','타이츠','조거 팬츠','트랙 팬츠','바람막이'):
            await call('keyword/'+text,'/api/search',{'query':text,'top_k':30,'target_audience':'all'})
        await call('recommend','/api/recommend',{**base,'top_n':30},method='GET')
        for key in list(svc.state.data):
            if key.startswith('cache:recommend:'):
                svc.state.data[key]['recommendations'].insert(0,{'item_id':DELTA_IDS[0]})
        safe=await call('recommend-old-cache','/api/recommend',{**base,'top_n':30},method='GET')
        check('old-cache-bypassed-not-deleted',not safe['cache_hit'])
        request={**base,'budget':200000,'season':'fall','include_outer':'yes','anchor_item_id':'4239128'}
        for key in DELTA_IDS:
            await call('removed-fixed/'+key,'/api/budget-set',{**request,'anchor_item_id':key},409)
        board=await call('eligible-fixed','/api/budget-set',request)
        rows=board['sets'][0]
        check('fixed-and-money',any(r['item_id']=='4239128' and r['locked'] for r in rows)
              and rows[0]['set_total_price']==sum(r['price'] for r in rows))
        swap={**base,'budget':200000,'season':'fall','item_ids':[r['item_id'] for r in rows],
            'swap_slot':'top','outfit_request_id':board['request_id'],'top_requirement':'thin_long_sleeve','limit':15}
        first=await call('thin-swap','/api/outfit/swap',swap)
        kept=[r for r in rows if r['slot']!='top']
        old=next(r for r in rows if r['slot']=='top')
        check('thin-swap-money-and-conditions',bool(first['alternatives']) and all(
            r['sleeve']=='long' and r['thickness']=='thin' and
            r['set_total_price']==sum(i['price'] for i in kept)+r['price'] and
            r['delta_price']==r['price']-old['price'] for r in first['alternatives']))
        wrong=[DELTA_IDS[0] if r['slot']=='bottom' else r['item_id'] for r in rows]
        await call('removed-current-swap','/api/outfit/swap',{**swap,'item_ids':wrong},409)
        key='cache:outfit_pool:'+user+':'+board['request_id']
        snapshot=svc.state.get(key); snapshot['pools']['bottom'].append({'item_id':DELTA_IDS[0],'raw':1,'item_score':1})
        svc.state.set(key,snapshot,60)
        await call('poisoned-snapshot','/api/outfit/swap',swap,409)
        await call('old-catalog-context','/api/budget-set',{**request,'expected_catalog_version':'v20261203-1800'},409)
        raw={r['item_id']:r for r in pq.read_table(BASE/'items.parquet').to_pylist()}
        with tempfile.TemporaryDirectory(prefix='catalog-final-') as directory:
            store=MemberStore(Path(directory)/'trial.sqlite3')
            _,a=store.authenticate('final_test_a','temporary-password-one','client-a',True)
            _,b=store.authenticate('final_test_b','temporary-password-two','client-b',True)
            item=raw[DELTA_IDS[0]]
            wishlist.add(store,a['id'],item,'v20261203-1800')
            row=wishlist.present(svc,wishlist.entries(store,a['id']))[0]
            check('old-wish-snapshot-preserved',row['snapshot']['price']==item['price'] and not row['current']['available'])
            check('old-wish-reentry-blocked',wishlist.admission(svc,item['item_id'])['status']=='excluded')
            check('wish-account-separated',wishlist.entries(store,b['id'])==[])
            original={'items':[{'item_id':item['item_id'],'name':item['name'],'price':item['price']}],
                      'total':item['price'],'remaining':1000}
            record=store.save(a['id'],'preserved-final-key','historical-snapshot','기존 시험 저장본',original)
            detail=current_status(svc,record)
            check('snapshot-specific-reason',detail['snapshot']==original and bool(detail['current']['items'][0]['eligibility']['message']))
            try:validate_items(svc,[item['item_id']],{})
            except MemberError as error:check('edit-requires-reselection',error.code=='saved_items_removed_from_outfit_catalog')
            else:raise AssertionError('removed item admitted to edit')
            reopened=MemberStore(store.path)
            check('sqlite-reopen-preserves-snapshot',reopened.get(a['id'],record['id'])['snapshot']==original)
            try:reopened.get(b['id'],record['id'])
            except MemberError as error:check('closet-account-separated',error.status==404)
            else:raise AssertionError('cross-account snapshot visible')
        with patch.dict(os.environ,{'CATALOG_RUNTIME':'production'}):
            try:__import__('common.catalog',fromlist=['Catalog']).Catalog(DATA)
            except ValueError as error:check('candidate-not-production',str(error)=='catalog_not_verified_published_version')
            else:raise AssertionError('candidate admitted to production')
        RESULT['completed']=True
        save(OUT/'verification.json', RESULT)
        print({'checks':len(RESULT['checks']),'failed':sum(not r['passed'] for r in RESULT['checks'])})
    finally:
        await client.aclose(); await internal.client.aclose()


if __name__=='__main__':
    environment.OUT=OUT
    with patch.dict(os.environ,environment.candidate_environment()):asyncio.run(run())
