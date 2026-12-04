import asyncio
import os
from unittest.mock import patch
import httpx
from api_gateway.app import create_app
from api_gateway.member_store import MemberStore
from api_gateway import wishlist
from tests.member_support import account_settings,proxy_headers,ORIGIN
from tools.thin_top_policy.harness import create
from tools.outfit_completeness.paths import published_environment


def test_additive_wishlist_migration_preserves_existing_tables(tmp_path):
    file=tmp_path/'existing.sqlite';store=MemberStore(file)
    _,member=store.authenticate('existing_member','test-password-only-2026','test',True)
    with store.db(write=True) as db:
        db.execute('INSERT INTO closets VALUES(?,?,?,?,?,?,?,?)',
                   ('old-snapshot',member['id'],'old-key','old-hash','기존 코디','{"total":12345}',1,0))
        db.execute('DROP TABLE wishlist')  # Recreate the pre-feature test schema only.
        before={name:[tuple(r) for r in db.execute('SELECT * FROM '+name)]
                for name in ('members','sessions','closets','attempts')}
    upgraded=MemberStore(file)
    with upgraded.db() as db:
        after={name:[tuple(r) for r in db.execute('SELECT * FROM '+name)] for name in before}
    assert before==after
    assert wishlist.add(upgraded,member['id'],{'item_id':'001','name':'바지','price':20000},'v1')
    assert wishlist.entries(upgraded,member['id'])[0]['item_id']=='001'


def test_wish_durable_unique_owner_and_snapshot(tmp_path):
    file=tmp_path/'members.sqlite';s=MemberStore(file)
    _,a=s.authenticate('wish_a','test-password-only-2026','test',True)
    _,b=s.authenticate('wish_b','test-password-only-2026','test',True)
    item={'item_id':'001','name':'검정 바지','price':20000}
    assert wishlist.add(s,a['id'],item,'v1')
    assert not wishlist.add(s,a['id'],{**item,'price':30000},'v2')
    s=MemberStore(file)
    assert wishlist.entries(s,a['id'])[0]['snapshot']['price']==20000
    assert not wishlist.entries(s,b['id'])
    wishlist.remove(s,b['id'],'001')
    assert len(wishlist.entries(s,a['id']))==1
    wishlist.remove(s,a['id'],'001');wishlist.remove(s,a['id'],'001')
    assert not wishlist.entries(s,a['id'])


def test_wishlist_auth_csrf_and_unavailable(tmp_path):
    env={**published_environment(),**account_settings(tmp_path),'AI_DISABLED':'1','ACCOUNT_AUTH_ENABLED':'1',
         'ACCOUNT_DB_PATH':str(tmp_path/'members.sqlite'),'ACCOUNT_ORIGIN':ORIGIN}
    async def run():
        svc,old,internal=await create();await old.aclose();app=create_app(svc)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers=proxy_headers()) as a, \
                   httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers=proxy_headers()) as b:
            assert (await a.get('/api/wishlist')).status_code==401
            for c,user in ((a,'wish_a'),(b,'wish_b')):
                await c.get('/api/account/me')
                m=(await c.post('/api/account/register',json={'username':user,'password':'test-password-only-2026'})).json()['member']
                c.headers['X-CSRF-Token']=m['csrf']
            key='4239128';url='/api/wishlist/'+key
            assert (await a.post(url,json={},headers={'X-CSRF-Token':'wrong'})).status_code==403
            assert (await a.post(url,json={},headers={'Origin':'https://wrong.test'})).status_code==403
            first=await a.post(url,json={});assert first.status_code==200
            assert (await a.post(url,json={})).json()['created'] is False
            assert len((await a.get('/api/wishlist')).json()['items'])==1
            assert (await b.get(url)).status_code==404
            await b.delete(url);assert (await a.get(url)).status_code==200
            assert (await a.post('/api/wishlist/missing',json={})).status_code==409
            from common.catalog_eligibility import classify
            leggings=next(i for i in svc.catalog.items.values() if classify(i)['reason']=='leggings')
            assert (await a.post('/api/wishlist/'+leggings['item_id'],json={})).status_code==409
            # An old saved wish remains inspectable but cannot yield a current
            # product for comparison/fixing after its eligibility changes.
            wishlist.add(svc.members,m['id'],leggings,svc.catalog.version)
            held=(await b.get('/api/wishlist/'+leggings['item_id'])).json()['item']
            assert not held['current']['available'] and held['current']['item'] is None
            assert held['snapshot']['name']==leggings['name']
            original=svc.catalog.items.pop(key)
            row=(await a.get(url)).json()['item']
            assert not row['current']['available'] and row['snapshot']['price']==original['price']
            assert all(k in first.json() for k in ('trace','request_id','catalog_version'))
        await internal.client.aclose()
    with patch.dict(os.environ,env):asyncio.run(run())
