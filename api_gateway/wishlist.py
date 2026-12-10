"""Member-owned product wishes; additive SQLite schema, no ranking side effects."""
import json
from fastapi import Request
from api_gateway.member_auth import current
from api_gateway.member_store import MemberError, canonical
from common.catalog_eligibility import blocked, classify

MAX_WISHES = 200
SNAPSHOT_FIELDS = ('item_id', 'name', 'brand', 'price', 'price_checked_at', 'product_url')
PRODUCT_FIELDS = SNAPSHOT_FIELDS + ('slot','color','fit','sleeve','thickness','season','gender',
    'category_l1','category_l2','purchase_unit','outfit_eligibility','discount_rate')


def admission(service,key):
    reason=blocked(service.catalog,key,'search')
    item=service.catalog.items.get(key)
    if reason or not item:return reason
    # Verified r4 admission is stage-aware; the legacy classifier would block packs again.
    if item.get('service_eligibility'):
        return None
    result=classify(item)
    return result if result['status']!='eligible' else None


def entries(store, user, key=None):
    with store.db() as db:
        sql='SELECT item_id,snapshot,created FROM wishlist WHERE member_id=?'
        params=[user]
        if key is not None:
            sql+=' AND item_id=?';params.append(key)
        rows=db.execute(sql+' ORDER BY created DESC,item_id',params).fetchall()
    if key is not None and not rows:
        raise MemberError(404,'wishlist_item_not_found')
    return [{'item_id':r['item_id'],'saved_at':r['created'],'snapshot':json.loads(r['snapshot'])} for r in rows]


def add(store, user, item, catalog_version):
    with store.db(write=True) as db:
        present=db.execute('SELECT 1 FROM wishlist WHERE member_id=? AND item_id=?',(user,item['item_id'])).fetchone()
        if not present:
            count=db.execute('SELECT COUNT(*) FROM wishlist WHERE member_id=?',(user,)).fetchone()[0]
            if count>=MAX_WISHES:raise MemberError(409,'wishlist_limit')
            snapshot={k:item[k] for k in SNAPSHOT_FIELDS if k in item}
            snapshot.update(catalog_version=catalog_version,image_url=f"/api/images/{item['item_id']}?size=thumb")
            db.execute('INSERT INTO wishlist VALUES(?,?,?,?)',(user,item['item_id'],canonical(snapshot),store.clock()))
    return not bool(present)


def remove(store, user, key):
    with store.db(write=True) as db:
        db.execute('DELETE FROM wishlist WHERE member_id=? AND item_id=?',(user,key))


def present(service, rows):
    for row in rows:
        item=service.catalog.items.get(row['item_id']);reason=admission(service,row['item_id'])
        row['current']={'available':bool(item) and not reason,'price':item.get('price') if item else None,
            'catalog_version':service.catalog.version,'eligibility':reason,
            'message':reason['message'] if reason else '현재 카탈로그에 없는 상품이에요.' if not item else None,
            'live_stock_checked':False,
            'item':{k:item[k] for k in PRODUCT_FIELDS if k in item} if item and not reason else None}
    return rows


def register_routes(app, require, respond):
    @app.get('/api/wishlist')
    async def listing(request: Request):
        svc=require();member=await current(svc,request,required=True)
        rows=await request.state.work.step('wishlist_list','내 찜 상품 조회','store',lambda:entries(svc.members,member['id']))
        return respond(request,{'items':present(svc,rows),'ai':{'provider_calls':0}})

    @app.api_route('/api/wishlist/{key}',methods=['GET','POST','DELETE'])
    async def item(key:str, request:Request):
        svc=require();member=await current(svc,request,required=True,mutation=request.method!='GET')
        work=request.state.work;user=member['id']
        if request.method=='POST':
            item=svc.catalog.items.get(key)
            if not item or admission(svc,key):raise MemberError(409,'wishlist_item_unavailable')
            created=await work.step('wishlist_save','상품 찜 저장','store',lambda:add(svc.members,user,item,svc.catalog.version))
            return respond(request,{'item_id':key,'saved':True,'created':created})
        if request.method=='DELETE':
            await work.step('wishlist_remove','상품 찜 해제','store',lambda:remove(svc.members,user,key))
            return respond(request,{'item_id':key,'saved':False})
        rows=await work.step('wishlist_detail','내 찜 상품 확인','store',lambda:entries(svc.members,user,key))
        return respond(request,{'item':present(svc,rows)[0]})
