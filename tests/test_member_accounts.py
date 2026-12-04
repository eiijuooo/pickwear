"""Real file-backed SQLite auth/ownership, with existing three-app ASGI catalog harness."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import httpx
import unittest
from pathlib import Path
import tempfile
import subprocess
import sys
import json
import sqlite3
from api_gateway.member_store import MemberStore, MemberError, SESSION_SECONDS
from api_gateway.member_auth import COOKIE
from tests.member_support import account_settings, proxy_headers
from api_gateway.app import create_app
from tools.thin_top_policy.harness import create
from tools.outfit_completeness.paths import published_environment

ORIGIN='https://member.test'
PASSWORD='test-only-unique-password-2026'


def test_durable_sessions_profiles_and_idempotent_snapshot(tmp_path):
    path=tmp_path/'accounts.sqlite3';now=[1000.0]
    store=MemberStore(path,clock=lambda:now[0])
    token,a=store.authenticate('member_a',PASSWORD,'peer',True)
    _,b=store.authenticate('member_b',PASSWORD,'peer',True)
    assert store.save_profile(a['id'],{'style_ids':['casual']},0)==(1,1)
    assert store.save_profile(a['id'],{'style_ids':['casual']},0)==(0,1)
    assert store.save_profile(a['id'],{'style_ids':['street']},0)==(-1,1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes=list(pool.map(lambda p:store.save_profile(a['id'],p,1), [{'style_ids':['street']},{'style_ids':[]}]))
    assert sorted(x[0] for x in writes)==[-1,1]
    snapshot={'items':[{'item_id':'001','price':123}], 'total':123}
    with ThreadPoolExecutor(max_workers=2) as pool:
        saves=list(pool.map(lambda _:store.save(a['id'],'request-key-123456','hash','나의 코디',snapshot),range(2)))
    assert saves[0]['id']==saves[1]['id']
    reopened=MemberStore(path,clock=lambda:now[0])
    assert reopened.session(token)['id']==a['id']
    assert reopened.get(a['id'],saves[0]['id'])['snapshot']==snapshot
    # A separate interpreter simulates a replaced process reading the same
    # volume. No memory/session cache or imported store object is shared.
    code="from api_gateway.member_store import MemberStore; import sys,json; p=json.load(sys.stdin); s=MemberStore(p['path']); _,m=s.authenticate(p['username'],p['password'],'restart'); print(json.dumps({'items':s.list(m['id']),'profile':s.profile(m['id'])}))"
    child=subprocess.run([sys.executable,'-c',code],input=json.dumps({'path':str(path),'username':'member_a','password':PASSWORD}),
                         text=True,capture_output=True,check=True)
    assert json.loads(child.stdout)['items'][0]['snapshot']==snapshot
    assert reopened.list(b['id'])==[]
    for method in (reopened.get,reopened.delete):
        with unittest.TestCase().assertRaises(MemberError) as error:method(b['id'],saves[0]['id'])
        assert error.exception.status==404
    reopened.delete(a['id'],saves[0]['id']);reopened.delete(a['id'],saves[0]['id'])
    with unittest.TestCase().assertRaises(MemberError):reopened.retry(a['id'],'request-key-123456','hash')
    now[0]+=SESSION_SECONDS
    assert reopened.session(token) is None


def test_auth_http_and_actual_outfit_save_edit(tmp_path):
    env={**published_environment(),**account_settings(tmp_path),'AI_DISABLED':'1','OUTFIT_SELECTION_POLICY':'complete-first-v1',
         'ACCOUNT_AUTH_ENABLED':'1','ACCOUNT_DB_PATH':str(tmp_path/'accounts.sqlite3'),'ACCOUNT_ORIGIN':ORIGIN}
    async def run():
        svc,old,internal=await create();await old.aclose()
        app=create_app(svc)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers=proxy_headers()) as a, \
                   httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers=proxy_headers()) as b:
            assert (await a.get('/api/account/me')).status_code==200
            assert (await b.get('/api/account/me')).status_code==200
            r=await a.post('/api/account/register',json={'username':'alice','password':PASSWORD})
            assert r.status_code==200,r.text
            assert 'HttpOnly' in r.headers['set-cookie'] and 'Secure' in r.headers['set-cookie']
            member=r.json()['member'];uid=member['id'];a.headers['X-CSRF-Token']=member['csrf']
            assert (await a.get('/api/account/me')).json()['member']['id']==uid
            r=await b.post('/api/account/register',json={'username':'alice','password':PASSWORD})
            assert r.status_code==409
            assert (await b.post('/api/account/login',json={'username':'alice','password':'wrong-password-long'})).status_code==401
            r=await b.post('/api/account/register',json={'username':'bob','password':PASSWORD});other=r.json()['member']
            b.headers['X-CSRF-Token']=other['csrf']
            assert (await b.get('/api/features/'+uid)).status_code==403
            headers={'Origin':'https://evil.test'}
            assert (await a.post('/api/account/logout',json={},headers=headers)).status_code==403
            select={'user_id':uid,'target_audience':'women','style_ids':['casual'],'expected_feature_version':0,
                    'policy_version':svc.styles.version,'label_version':svc.styles.label_version}
            r=await a.post('/api/style-profile',json=select);assert r.status_code==200,r.text
            assert (await a.post('/api/style-profile',json=select,headers={'X-CSRF-Token':'wrong'})).status_code==403
            assert (await a.post('/api/style-profile',json={**select,'user_id':other['id']})).status_code==403
            guard={'preference_mode':'style_v2','expected_feature_version':1,'policy_version':svc.styles.version,
                   'label_version':svc.styles.label_version,'expected_catalog_version':svc.catalog.version}
            event={'user_id':uid,'event_type':'click','item_id':'6064496','event_id':'isolated-event-once'}
            for duplicate in (False,True):
                r=await a.post('/api/events',json=event);assert r.status_code==200,r.text
                assert r.json()['duplicate']==duplicate
            assert not any(uid in k and 'user:' in k for k in svc.state.data)
            params={'user_id':uid,**guard,'target_audience':'women','budget':150000,'season':'winter',
                    'anchor_item_id':'6064496','top_requirement':'thin_long_sleeve','include_outer':'auto'}
            r=await a.post('/api/budget-set',json=params);assert r.status_code==200,r.text
            board=r.json();assert board['sets']
            rows=board['sets'][0];seen=[]
            for _ in range(2):
                r=await a.post('/api/outfit/swap',headers={'X-Catalog-Guard':'1'},json={
                    'user_id':uid,**guard,'budget':params['budget'],'target_audience':'women','season':'winter',
                    'item_ids':[i['item_id'] for i in rows],'swap_slot':'top','outfit_request_id':board['request_id'],
                    'top_requirement':'thin_long_sleeve','exclude_item_ids':seen})
                assert r.status_code==200,r.text
                alternatives=r.json()['alternatives'];assert alternatives
                chosen=alternatives[0];seen.extend(i['item_id'] for i in alternatives)
                rows=[chosen if i['slot']=='top' else i for i in rows]
            payload={'name':'교체한 겨울 코디','idempotency_key':'same-request-key-12345','outfit_request_id':board['request_id'],
                     'item_ids':[i['item_id'] for i in rows],'top_requirement':'thin_long_sleeve'}
            r=await a.post('/api/closet',json=payload);assert r.status_code==200,r.text
            record=r.json()['outfit'];key=record['id']
            assert record['snapshot']['total']==sum(i['price'] for i in rows)
            assert record['snapshot']['params']['preference_mode']=='style_v2'
            assert record['snapshot']['params']['include_outer']==params['include_outer']
            assert record['snapshot']['items'][0]['item_id']==rows[0]['item_id']
            assert (await a.post('/api/closet',json={**payload,'total':1})).status_code==422
            assert (await a.post('/api/closet',json={**payload,'idempotency_key':'anchor-missing-key-1234','item_ids':[i['item_id'] for i in rows if i['item_id']!='6064496']})).status_code in (409,422)
            assert (await a.post('/api/closet',json=payload)).json()['outfit']['id']==key
            assert (await b.get('/api/closet/'+key)).status_code==404
            assert (await b.delete('/api/closet/'+key)).status_code==404
            assert not (await b.get('/api/closet')).json()['outfits']
            lock=sqlite3.connect(tmp_path/'accounts.sqlite3');lock.execute('BEGIN IMMEDIATE')
            try:
                blocked=await a.post('/api/closet',json=payload)
                assert blocked.status_code==503 and blocked.json()['error']=='account_storage_unavailable'
            finally:lock.rollback();lock.close()
            assert (await a.post('/api/closet',json=payload)).json()['outfit']['id']==key
            # New service objects + empty transient state, same durable database.
            svc.members=MemberStore(tmp_path/'accounts.sqlite3');svc.state.data.clear()
            assert (await a.post('/api/closet',json=payload)).json()['outfit']['id']==key
            assert (await a.get('/api/features/'+uid)).json()['features']['feature_version']==1
            assert (await a.get('/api/closet/'+key)).json()['outfit']['snapshot']==record['snapshot']
            r=await a.post('/api/closet/'+key+'/edit',json={});assert r.status_code==200,r.text
            restored=r.json();assert restored['request_id']!=board['request_id']
            assert [i['item_id'] for i in restored['sets'][0]]==payload['item_ids']
            assert restored['sets'][0][0]['set_total_price']==record['snapshot']['total']
            changed=svc.catalog.items[payload['item_ids'][0]];before=changed['price'];changed['price']+=100
            try:
                historical=(await a.get('/api/closet/'+key)).json()['outfit']
                assert historical['snapshot']['total']==record['snapshot']['total']
                assert historical['current']['items'][0]['price_changed']
                fresh=(await a.post('/api/closet/'+key+'/edit',json={})).json()
                assert fresh['sets'][0][0]['set_total_price']==record['snapshot']['total']+100
            finally:changed['price']=before
            assert (await a.post('/api/account/logout',json={})).status_code==200
            assert (await a.get('/api/closet')).status_code==401
            assert (await a.get('/api/features/'+uid)).status_code==401
            # A separate browser session signs into same durable account.
            r=await a.post('/api/account/login',json={'username':'alice','password':PASSWORD});assert r.status_code==200
            a.headers['X-CSRF-Token']=r.json()['member']['csrf']
            assert (await a.get('/api/closet')).json()['outfits'][0]['id']==key
            assert (await a.delete('/api/closet/'+key)).status_code==200
        await internal.client.aclose()
    with patch.dict(os.environ,env):asyncio.run(run())


if __name__=='__main__':
    for test in (test_durable_sessions_profiles_and_idempotent_snapshot,test_auth_http_and_actual_outfit_save_edit):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'tmp') as folder:test(Path(folder))
        print(test.__name__+': passed')
