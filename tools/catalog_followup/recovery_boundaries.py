"""Narrow post-deployment HTTPS, real Redis and SQLite boundary evidence."""
import json
import re
import hashlib
from .recovery_live import member,client,progress,BACKUP
from .railway_release import *
from .recovery_deploy import protected,check_settings

BLOCKED=('6017260','5381185','4851403','5110280')
PACK='1685307'


def main():
    path=DEST/'live-boundaries.json';assert not path.exists()
    out={'at_kst':now(),'checks':[],'requests':[],
         'scope':'real public HTTPS and private service HTTP, real Redis/SQLite; no AI calls'}
    def check(name,value):
        out['checks'].append({'name':name,'passed':bool(value)})
        progress(path,out);assert value,name
    def request(c,name,method,url,status=200,body=None,headers=None):
        r=c.request(method,url,json=body,headers=headers)
        try:data=r.json()
        except ValueError:data={}
        out['requests'].append({'name':name,'status':r.status_code,
            'request_id':data.get('request_id'),'catalog':data.get('catalog_version'),
            'error':data.get('error')})
        check(name,r.status_code==status);return data
    a,am=member('jiwon');b,bm=member('taehyun');anonymous=client()
    try:
        flows={k:read(DEST/('live-http-'+k+'.json')) for k in ('jiwon','taehyun')}
        for k,x in flows.items():check(k+'/prior_live_flow',x.get('passed'))
        a_id=flows['jiwon']['saved']['id'];b_id=flows['taehyun']['saved']['id']
        for c,other_id,own_id,k in ((a,b_id,a_id,'jiwon'),(b,a_id,b_id,'taehyun')):
            rows=request(c,k+'/list','GET','/api/closet')['outfits']
            check(k+'/own_only',own_id in {x['id'] for x in rows} and other_id not in {x['id'] for x in rows})
            request(c,k+'/cross_read','GET','/api/closet/'+other_id,404)
            request(c,k+'/cross_delete','DELETE','/api/closet/'+other_id,404)
            request(c,k+'/own_preserved','GET','/api/closet/'+own_id)
        request(anonymous,'member_list_requires_session','GET','/api/closet',401)
        request(anonymous,'member_uuid_not_legacy_access','GET','/api/features/'+am['id'],401)
        request(a,'wrong_origin_rejected','POST','/api/wishlist/'+PACK,403,{}, {'Origin':'https://invalid.example'})
        request(a,'wrong_csrf_rejected','POST','/api/wishlist/'+PACK,403,{}, {'X-CSRF-Token':'invalid-audit'})
        pack=request(a,'pack_product','GET','/api/items/'+PACK)['item']
        check('pack_whole_price_and_count',pack['price']==19900 and pack['purchase_unit']['count']==3
              and pack['purchase_unit']['price_scope']=='whole_purchase')
        request(a,'pack_wishlist_allowed','POST','/api/wishlist/'+PACK,body={})
        packwish=request(a,'pack_saved_detail','GET','/api/wishlist/'+PACK)['item']
        check('pack_saved_whole_price',packwish['snapshot']['price']==19900 and packwish['current']['available'])
        base=flows['jiwon']['context']
        for key in (*BLOCKED,PACK):
            request(a,'anchor_block/'+key,'POST','/api/budget-set',409,{**base,'anchor_item_id':key,'budget':200000})
        for key in BLOCKED:request(a,'wishlist_block/'+key,'POST','/api/wishlist/'+key,409,{})
        old=dict(base,expected_catalog_version='v20261203-1935')
        request(a,'old_catalog_guard','POST','/api/personalized-search',409,{**old,'query':'바지'})
        record=request(a,'saved_edit_new_context','POST','/api/closet/'+a_id+'/edit',body={})
        check('saved_edit_same_items',set(x['item_id'] for x in record['sets'][0])==
              set(x['item_id'] for x in flows['jiwon']['final']))
        # A new edit context must permit another swap while keeping its anchor and outer.
        current=record['sets'][0];kept=[x for x in current if x['slot']!='top'];top=next(x for x in current if x['slot']=='top')
        swapped=request(a,'saved_edit_top_alternatives','POST','/api/outfit/swap',body={**base,
            'budget':200000,'season':'fall','item_ids':[x['item_id'] for x in current],
            'swap_slot':'top','outfit_request_id':record['request_id'],'limit':15,'top_requirement':'thin_long_sleeve'})
        check('saved_edit_swaps_keep_money',bool(swapped['alternatives']) and all(
            x['sleeve']=='long' and x['thickness']=='thin' and x['item_id']!=top['item_id']
            and x['delta_price']==x['price']-top['price']
            and x['set_total_price']==sum(k['price'] for k in kept)+x['price']<=200000
            for x in swapped['alternatives']))
        request(a,'old_label_guard','POST','/api/outfit/swap',409,{**base,'label_version':'previous-label-version',
            'budget':200000,'season':'fall','item_ids':[x['item_id'] for x in current],
            'swap_slot':'top','outfit_request_id':record['request_id'],'limit':15,'top_requirement':'thin_long_sleeve'})
        rows,volumes=service_rows();protected(rows,volumes)
        for role in (*ROLES,'frontend'):check_settings(role,rows)
        out['runtime']=remote(rows['api-gateway']['instance'],REMOTE.replace('BACKUP_PATH',repr(BACKUP)))
        for name,value in out['runtime']['checks'].items():check(name,value)
        out['private_http']=remote(rows['search-engine']['instance'],SEARCH_REMOTE)
        for name,value in out['private_http']['checks'].items():check(name,value)
        with httpx.Client(base_url=CUSTOMER,timeout=30,trust_env=False) as public:
            r=public.get('/');check('public_entry_200',r.status_code==200)
            old_assets=read(DEST/'predeploy.json')['assets']
            assets={u:hashlib.sha256(public.get(u).content).hexdigest()
                    for u in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',r.text)}
            check('frontend_bundle_unchanged',assets==old_assets)
            check('customer_admin_boundary',public.get('/api/admin/').status_code==404)
            out['assets']=assets
        out['passed']=True;progress(path,out)
        print({'passed':True,'checks':len(out['checks']),'scope':out['scope']})
    except Exception as e:
        out.update(passed=False,error_type=type(e).__name__,error=str(e));progress(path,out);raise
    finally:a.close();b.close();anonymous.close()


REMOTE=r'''
import os,json,sqlite3,asyncio
from types import SimpleNamespace
from common.catalog import Catalog
from common.redis_state import RedisState
from common.catalog_stages import allowed
from api_gateway.service import GatewayService,Work
from api_gateway.closet import current_status,validate_items
from api_gateway.member_store import MemberError
c=Catalog(os.environ['DATA_DIR']);s=RedisState();checks={}
checks['real_redis_ping']=bool(s.run(lambda r:r.ping())[0])
svc=SimpleNamespace(catalog=c,state=s)
key='audit:catalog-maintenance-r5:excluded-cache-boundary'
assert s.get(key) is None
body={'results':[{'item_id':'6017260'}]};s.set(key,body,60)
checks['actual_redis_old_excluded_cache_bypassed']=asyncio.run(GatewayService.cache_get(svc,key,Work('r5-cache-boundary'))) is None
checks['cache_record_not_deleted']=s.get(key)==body
snapshot={'snapshot':{'items':[{'item_id':'6017260','name':'과거 저장 상품','price':19900}],'total':19900}}
original=json.loads(json.dumps(snapshot));view=current_status(svc,snapshot)
checks['old_snapshot_preserved']=view['snapshot']==original['snapshot']
checks['old_excluded_snapshot_reason']=view['current']['items'][0]['eligibility']['reason']=='dedicated_exercise_sale'
try:validate_items(svc,['6017260'],{})
except MemberError as e:checks['excluded_snapshot_reedit_blocked']=e.code=='saved_items_removed_from_outfit_catalog'
else:checks['excluded_snapshot_reedit_blocked']=False
checks['fashion_sporty_retained']=all(k in c.items and allowed(c.items[k],'outfit') for k in ('4311929','2359698','5774848','3579885'))
checks['all_excluded_absent_catalog']=not set(c.items)&set(c.eligibility_blocked)
checks['pack_all_outfit_stages_blocked']=all(not allowed(c.items['1685307'],x) for x in ('anchor','outfit','swap','recommend','label'))
checks['soldout_all_purchase_stages_blocked']=all(not allowed(c.items['5110280'],x) for x in ('search','anchor','outfit','swap','recommend'))
db=sqlite3.connect('file:'+os.environ['ACCOUNT_DB_PATH']+'?mode=ro',uri=True)
db.execute('ATTACH DATABASE ? AS old',('file:'+BACKUP_PATH+'?mode=ro',))
checks['sqlite_integrity']=db.execute('pragma integrity_check').fetchone()[0]=='ok'
preserved={}
for table,cols in [('members','id,username,salt,password_hash,created'),('closets','*'),('wishlist','*')]:
    missing=db.execute('SELECT COUNT(*) FROM (SELECT '+cols+' FROM old.'+table+' EXCEPT SELECT '+cols+' FROM main.'+table+')').fetchone()[0]
    checks['original_'+table+'_preserved']=missing==0;preserved[table]={'before':db.execute('SELECT COUNT(*) FROM old.'+table).fetchone()[0],'now':db.execute('SELECT COUNT(*) FROM main.'+table).fetchone()[0],'missing_or_changed':missing}
db.close()
print(json.dumps({'checks':checks,'preservation':preserved,'real_redis_cache_test':'new isolated audit key, 60s TTL; existing customer cache untouched','snapshot_boundary':'synthetic old snapshot through actual runtime validators; actual stored rows separately compared'}))
'''

SEARCH_REMOTE=r'''
import json,urllib.request
from common.catalog import Catalog
import os
c=Catalog(os.environ['DATA_DIR']);checks={};responses=[]
queries=[('negative','카키는 빼고 검정 바지 6만원 이하'),('navy','검정 말고 네이비 바지 6만원 이하'),('conflict','검정 바지 검정은 제외 6만원 이하'),('pack',c.items['1685307']['name'])]
for name,q in queries:
    req=urllib.request.Request('http://127.0.0.1:8002/search',data=json.dumps({'query':q,'top_k':100}).encode(),headers={'Content-Type':'application/json','X-AI-Allow':'0','X-Request-ID':'r5-rule-'+name})
    try:
        with urllib.request.urlopen(req,timeout=20) as r:d=json.load(r);status=r.status
    except urllib.error.HTTPError as e:d=json.load(e);status=e.code
    rows=d.get('results',[]);checks[name+'/http']=status==200
    checks[name+'/no_provider']=d.get('ai',{}).get('provider_calls',0)==0
    if name=='negative':checks[name+'/conditions']=bool(rows) and all(x['color']=='black' and x['price']<=60000 for x in rows)
    elif name=='navy':checks[name+'/conditions']=bool(rows) and all(x['color']=='navy' and x['price']<=60000 for x in rows)
    elif name=='conflict':checks[name+'/empty']=not rows
    else:checks[name+'/whole_pack_search']=any(x['item_id']=='1685307' and x['price']==19900 for x in rows)
    responses.append({'name':name,'query':q,'status':status,'request_id':d.get('request_id'),'catalog':d.get('catalog_version'),'results':rows,'trace':d.get('trace')})
print(json.dumps({'scope':'actual private search HTTP; X-AI-Allow:0 rule/keyword fallback, not AI interpretation','checks':checks,'responses':responses}))
'''


if __name__=='__main__':main()
