"""Actual customer HTTPS/Redis/SQLite verification; no replay and no AI refresh."""
import argparse
import base64
import copy
import hashlib
import json
import time
import httpx
from dotenv import dotenv_values
from common.ai_gateway import image_input
from tools.price_candidate_regression import CASES,PHOTO_DIR,ANCHORS,guard
from tools.railway_mac_readiness import REMOTE,REFERENCES
from .railway_release import *
from .recovery_deploy import protected,check_settings

TIMEOUT=45
BACKUP='/state/customer-backups/pre-maintenance-r5-20261209.sqlite3'


def client():
    return httpx.Client(base_url=CUSTOMER,timeout=TIMEOUT,trust_env=False,
        headers={'Origin':CUSTOMER,'X-Catalog-Guard':'1'})


def member(key):
    cfg=dotenv_values(ROOT/'data/runtime/two-persona-demo-20261203/accounts.env',interpolate=False)
    c=client();c.get('/api/account/me').raise_for_status()
    r=c.post('/api/account/login',json={'username':cfg[key.upper()+'_USERNAME'],'password':cfg[key.upper()+'_PASSWORD']})
    r.raise_for_status();m=r.json()['member'];c.headers['X-CSRF-Token']=m['csrf']
    assert all(x in r.headers.get('set-cookie','') for x in ('__Host-','Secure','HttpOnly'))
    return c,m


def clean(x):
    if isinstance(x,dict):return {k:('[redacted]' if k in ('csrf','password','token','username','password_hash','salt') else
        {'present':bool(v)} if k in ('image_base64','image') and isinstance(v,str) else clean(v)) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    return x


def progress(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.next.json');temp.write_text(json.dumps(clean(value),ensure_ascii=False,indent=2)+'\n');temp.replace(path)


def probes(name):
    rows,volumes=service_rows();protected(rows,volumes)
    inv=read(DEST/'transfer-inventory.json');expected={k:v for k,v in inv['files'].items()
        if k.startswith(('common/','api_gateway/','search_engine/','rec_models/','persona/'))}
    refs=[]
    for key,filename,query in REFERENCES:
        body=(PHOTO_DIR/filename).read_bytes();refs.append({'name':key,'query':query,
            'source_sha256':hashlib.sha256(body).hexdigest(),'normalized_sha256':hashlib.sha256(image_input(body)).hexdigest()})
    result={}
    for role in ('search-engine','api-gateway'):
        binding='ROLE='+repr(role)+'\nREFERENCES='+repr(refs)+'\nEXPECTED='+repr(expected)+'\nEXPECTED_SHA='+repr(inv['source_bundle_sha256'])+'\n'
        result[role]=remote(rows[role]['instance'],binding+REMOTE)
    save(DEST/name,{'at_kst':now(),'roles':result,'scope':'read-only actual Redis/cache/model/SQLite; no provider calls'})
    print({r:{'catalog':v['catalog'],'labels':v['label_count'],'used':v['used'],'cache':v['cache']} for r,v in result.items()})


def flow(key):
    path=DEST/('live-http-'+key+'.json');assert not path.exists(),'preserve prior live attempt'
    cache=read(DEST/'cache-before-live.json')['roles']['search-engine']['cache'][key]
    assert all(v['present'] and v['valid_shape'] and v['ttl_seconds']>600 for v in cache.values()),'cache_missing_do_not_refresh'
    case=CASES[key];c,m=member(key)
    out={'at_kst':now(),'scope':'actual external HTTPS, nginx, three backend services, real Redis and member SQLite',
        'requests':[],'checks':[],'provider_calls':0,'human_selection':False}
    def check(name,value):
        out['checks'].append({'name':name,'passed':bool(value)});progress(path,out);assert value,name
    def call(name,url,payload=None,status=200,method=None):
        start=time.perf_counter();r=c.request(method or ('GET' if payload is None else 'POST'),url,json=payload)
        body=r.json();out['requests'].append({'name':name,'path':url,'status':r.status_code,
            'milliseconds':round((time.perf_counter()-start)*1000,2),'input':clean(payload),'body':clean(body)})
        progress(path,out);check(name+'/status',r.status_code==status)
        check(name+'/envelope',all(k in body for k in ('trace','catalog_version','request_id')))
        calls=body.get('ai',{}).get('provider_calls',0);out['provider_calls']+=calls
        check(name+'/no_provider',calls==0);return body
    try:
        out['original_closets']=call('existing_saves','/api/closet')['outfits']
        out['original_wishes']=call('existing_products','/api/wishlist')['items']
        features=call('read_profile','/api/features/'+m['id'])['features']
        styles=call('registry','/api/styles')
        selected=call('confirm_profile','/api/style-profile',{'user_id':m['id'],'target_audience':case['target'],
            'style_ids':[case['style']],'expected_feature_version':features['feature_version'],
            'policy_version':styles['policy_version'],'label_version':styles['label_version']})
        base={'user_id':m['id'],**guard(selected['applied_style'])};out['context']=base
        payload={**base,'query':case['query'],'image_base64':base64.b64encode((PHOTO_DIR/case['file']).read_bytes()).decode(),'top_k':30}
        search=call('photo_text_search','/api/personalized-search',payload);out['search']=search
        found=search['similarity_results'];check('strict_black_pants_under60000',bool(found) and all(
            x['color']=='black' and x['price']<=60000 and x['slot']=='bottom' for x in found))
        check('both_cached_vectors',any(t.get('stage')=='Q4' and len(t.get('vector_inputs',[]))==2 for t in search['trace']))
        anchor=ANCHORS[key];check('anchor_from_actual_results',anchor in {x['item_id'] for x in found})
        comparison=[next(x for x in found if x['item_id']==anchor),next(x for x in found if x['item_id']!=anchor)]
        out['comparison']=comparison
        for row in comparison:call('save_product/'+row['item_id'],'/api/wishlist/'+row['item_id'],{})
        season='fall' if case['season']=='autumn' else case['season']
        params={**base,'anchor_item_id':anchor,'season':season,'include_outer':case['outer'],'budget':case['budget']}
        board=call('fixed_outfit','/api/budget-set',params);chosen=0 if key=='jiwon' else 1
        check('requested_set_returned',len(board['sets'])>chosen)
        current=board['sets'][chosen];out['set_number']=chosen+1;out['initial']=copy.deepcopy(current)
        check('anchor_locked',any(x['item_id']==anchor and x['locked'] for x in current))
        kept=copy.deepcopy([x for x in current if x['slot']!='top']);seen=[];out['swaps']=[]
        requirement='thin_long_sleeve' if key=='jiwon' else None
        for n in range(2):
            top=next(x for x in current if x['slot']=='top')
            reply=call('top_alternatives_'+str(n+1),'/api/outfit/swap',{**base,'budget':case['budget'],'season':season,
                'item_ids':[x['item_id'] for x in current],'swap_slot':'top','outfit_request_id':board['request_id'],
                'limit':15,'exclude_item_ids':seen,'top_requirement':requirement})
            options=reply['alternatives'];check('options_returned_'+str(n),bool(options))
            check('current_not_reapplied_'+str(n),all(x['item_id']!=top['item_id'] for x in options))
            check('swap_money_'+str(n),all(x['set_total_price']==sum(i['price'] for i in kept)+x['price']<=case['budget']
                and x['delta_price']==x['price']-top['price'] for x in options))
            if requirement:check('registered_thin_long_'+str(n),all(x['sleeve']=='long' and x['thickness']=='thin' for x in options))
            current=[options[0] if x['slot']=='top' else x for x in current];seen.extend(x['item_id'] for x in options)
            out['swaps'].append(options[0]);check('other_slots_kept_'+str(n),[x for x in current if x['slot']!='top']==kept)
        name='코디'+str(chosen+1)
        saved=call('save_current_outfit','/api/closet',{'name':name,'idempotency_key':'maintenance-r5-20261209-'+key,
            'outfit_request_id':board['request_id'],'item_ids':[x['item_id'] for x in current],'top_requirement':requirement})['outfit']
        out['saved']=saved;out['final']=current;out['total']=sum(x['price'] for x in current);out['remaining']=case['budget']-out['total']
        check('saved_current_total',saved['snapshot']['total']==out['total'] and saved['snapshot']['remaining']==out['remaining'])
        independent,other=member(key)
        try:
            detail=independent.get('/api/closet/'+saved['id']);detail.raise_for_status()
            check('independent_HTTP_session_restores_same_snapshot',detail.json()['outfit']['snapshot']==saved['snapshot'])
            out['independent_http_session']=True;out['browser_restoration']='pending separate UI check'
        finally:independent.close()
        out['passed']=True;progress(path,out)
        print({'case':key,'passed':True,'set':chosen+1,'items':[x['item_id'] for x in current],
            'total':out['total'],'remaining':out['remaining'],'provider_calls':out['provider_calls']})
    except Exception as e:
        out['passed']=False;out['failure']={'type':type(e).__name__,'message':str(e)};progress(path,out);raise
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('probe_before','probe_after','jiwon','taehyun'));a=p.parse_args()
    if a.action.startswith('probe_'):probes('cache-'+a.action.split('_')[1]+'-live.json')
    else:flow(a.action)
