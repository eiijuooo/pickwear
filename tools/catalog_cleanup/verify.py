"""Three actual ASGI APIs + real disposable SQLite; no live Redis or provider."""
import asyncio
import base64
import copy
import hashlib
import json
import os
import tempfile
from time import perf_counter
from unittest.mock import patch

import httpx
import numpy as np
import pyarrow.parquet as pq

from common.catalog_eligibility import classify
from common.catalog import Catalog
from common import ai_gateway
from common.style_artifact import digest
from data_pipeline.s8_publish import validate_artifacts
from api_gateway.app import create_app
from api_gateway.closet import current_status, validate_items
from api_gateway.member_store import MemberStore, MemberError
from api_gateway.service import Work
from rec_models.catalog import RecCatalog
from search_engine.engine import SearchEngine
from search_engine.app import create_app as search_app
from search_engine.retrieval import vector_candidates
from tools.thin_top_policy import harness
from tools.railway_quality.paths import guard, PHOTO
from tools.member_final.cache_adapter import CachedOnlyAI
from tools.member_final.paths import QUERY
from .audit import ROOT, BASE, OUT, NEW_VERSION, read, save, sha
from .build import DATA, RELEASE
from .environment import candidate_environment

RESULT = {'scope': 'real gateway/search/rec ASGI requests; memory Redis adapter; real temporary SQLite; no production mutation',
          'checks': [], 'responses': [], 'provider_calls': 0}
SAMPLES = ('브라','스포츠 브라','팬티','내복','수영복','래쉬가드','3팩 티셔츠',
           '점프수트','러닝 티셔츠','조거 팬츠','트랙 팬츠','바람막이','브라운 티셔츠','이너 긴팔')


def check(name, passed, **details):
    RESULT['checks'].append({'name': name, 'passed': bool(passed), **details})
    save(OUT/'verification.json', RESULT)
    assert passed, name


def all_rows(body):
    return body.get('results', [])+body.get('recommendations', [])+body.get('alternatives', [])+[
        row for group in body.get('sets', []) for row in group]


def structural(cat):
    base = {r['item_id']:r for r in pq.read_table(BASE/'items.parquet').to_pylist()}
    check('full_partition', len(cat.items)+len(cat.eligibility_blocked)==len(base))
    check('all_operating_rows_eligible', all(classify(i)['status']=='eligible' for i in cat.items.values()))
    check('zero_blocked_keyword_or_vector_ids', not set(cat.eligibility_blocked)&(set(cat.items)|set(cat.ids)))
    check('every_retained_price_and_confirmation_date_unchanged', all(i['price']==base[k]['price'] and i['price_checked_at']==base[k]['price_checked_at'] for k,i in cat.items.items()))
    old_ids = read(BASE/'item_ids.json');old_matrix=np.load(BASE/'item_embeddings.npy',allow_pickle=False)
    positions={k:n for n,k in enumerate(old_ids)}
    check('all_retained_vectors_byte_identical',np.array_equal(cat.matrix,old_matrix[[positions[k] for k in cat.ids]]))
    blocked_vectors=[k for k in cat.eligibility_blocked if k in positions]
    # Every removed indexed garment is used as a retrieval query; not a new AI embedding.
    returned = set()
    for key in blocked_vectors:
        returned.update(r['item_id'] for r in vector_candidates(cat,old_matrix[positions[key]],limit=5))
    check('removed_image_vectors_cannot_retrieve_removed_ids',not returned & set(cat.eligibility_blocked),query_vectors=len(blocked_vectors),scope='stored product-vector retrieval, not photo semantic accuracy')
    assets={r['item_id']:r for r in pq.read_table(DATA/'index'/NEW_VERSION/'assets.snapshot.parquet').to_pylist()}
    consistency=validate_artifacts(DATA/'index'/NEW_VERSION,list(cat.items.values()),assets,None,len(base)-164)
    check('s8_local_structure_and_retention',all(v['status'] in ('PASS','N/A','UNVERIFIED') for v in consistency['checks'].values()),checks=consistency)
    check('object_store_was_not_falsely_verified',consistency['checks']['object_keys']['status']=='UNVERIFIED')
    old_scores={r['item_id']:r for r in pq.read_table(BASE/'item_persona_scores.parquet').to_pylist()}
    check('retained_type_scores_unchanged',all(cat.persona_scores[k]=={p:old_scores[k][p] for p in cat.registry} for k in cat.items))
    for k in ('4404770','7047393','6746973','1538592','2502967','1100326','3579885','1882525'):
        check('normal_clothing_retained/'+k,k in cat.items)


async def run():
    with patch.object(harness,'SNAPSHOT',DATA):
        svc,client,internal=await harness.create()
    cat=svc.catalog;structural(cat)
    async def call(name,path,payload=None,expected=200):
        start=perf_counter()
        response=await (client.get(path,params=payload) if path=='/api/recommend' else
                        client.post(path,json=payload) if payload is not None else client.get(path))
        body=response.json()
        RESULT['responses'].append({'name':name,'path':path,'input':payload,'status':response.status_code,
            'milliseconds':(perf_counter()-start)*1000,'body':body})
        check(name+'/status',response.status_code==expected,actual=response.status_code)
        check(name+'/envelope',all(k in body for k in ('trace','request_id','catalog_version')))
        check(name+'/eligible',all(row['item_id'] in cat.items for row in all_rows(body)))
        return body
    try:
        user='fefd0001-0000-4000-8000-000000000001'
        saved=await harness.select(svc,client,user,'women',['casual'])
        meta=guard(saved['applied_style']);base={**meta,'user_id':user}
        for query in SAMPLES:
            await call('keyword/'+query,'/api/search',{'query':query,'top_k':30,'target_audience':'all'})
        await call('personalized-sports','/api/personalized-search',{**base,'query':'러닝 바람막이','top_k':30})
        await call('recommend','/api/recommend',{**base,'top_n':50})
        for key in list(svc.state.data):
            if key.startswith('cache:recommend:'):
                svc.state.data[key]['recommendations'].insert(0,{'item_id':'3913527'})
        safe=await call('recommend-poisoned-old-cache','/api/recommend',{**base,'top_n':50})
        check('recommend-cache-bypass',not safe['cache_hit'])
        p={**base,'budget':200000,'season':'winter','include_outer':'auto','anchor_item_id':'4239128'}
        for key in ('3913527','5429106','1685307','3882591','1530516'):
            await call('old-card-fix/'+key,'/api/budget-set',{**p,'anchor_item_id':key},409)
        normal=await call('fixed-outfit','/api/budget-set',p)
        rows=normal['sets'][0];kept=[i for i in rows if i['slot']!='top'];old=next(i for i in rows if i['slot']=='top')
        check('fixed-and-exact-total',any(i['item_id']=='4239128' and i['locked'] for i in rows) and rows[0]['set_total_price']==sum(i['price'] for i in rows))
        sp={**base,'budget':p['budget'],'season':'winter','item_ids':[i['item_id'] for i in rows],
            'swap_slot':'top','outfit_request_id':normal['request_id'],'limit':15,'top_requirement':'thin_long_sleeve'}
        first=await call('thin-top-first','/api/outfit/swap',sp)
        choice=first['alternatives'][0]
        check('first-swap-money',choice['set_total_price']==sum(i['price'] for i in kept)+choice['price'] and choice['delta_price']==choice['price']-old['price'])
        sp['item_ids']=[choice['item_id'] if i['slot']=='top' else i['item_id'] for i in rows]
        sp['exclude_item_ids']=[old['item_id'],choice['item_id']]
        second=await call('thin-top-second','/api/outfit/swap',sp)
        check('two-thin-swaps-and-money',bool(second['alternatives']) and all(i['sleeve']=='long' and i['thickness']=='thin' and i['set_total_price']==sum(r['price'] for r in kept)+i['price'] for i in second['alternatives']))
        await call('old-removed-current-swap','/api/outfit/swap',{**sp,'item_ids':['3913527']+[i['item_id'] for i in kept]},409)
        snapshot_key='cache:outfit_pool:'+user+':'+normal['request_id']
        snapshot=svc.state.get(snapshot_key)
        snapshot['pools']['top'].append({'item_id':'3913527','raw':1,'item_score':1})
        svc.state.set(snapshot_key,snapshot,60)
        await call('polluted-old-outfit-pool','/api/outfit/swap',sp,409)
        await call('general-outfit','/api/budget-set',{k:v for k,v in p.items() if k!='anchor_item_id'})
        await call('old-catalog-tab','/api/budget-set',{**p,'expected_catalog_version':BASE.name},409)
        # Successful original vectors only, with exact input and original expiration.
        cache_file=ROOT/'output/member-mentoring-20261203/live-cache-copy.json'
        with patch.dict(os.environ,{'MEMBER_CACHE_FILE':str(cache_file)}):
            ai=CachedOnlyAI()
        engine=SearchEngine(cat,ai=ai,ai_disabled=False)
        transport=httpx.ASGITransport(app=search_app(engine))
        with patch.object(ai_gateway,'configuration',return_value={'AI_DISABLED':'0','LLM_API_KEY':None}):
            async with httpx.AsyncClient(transport=transport,base_url='http://isolated-search') as c:
                for query in ('',QUERY):
                    payload={'query':query,'image_base64':base64.b64encode(PHOTO.read_bytes()).decode(),'top_k':30}
                    response=await c.post('/search',json=payload);body=response.json()
                    check('cached-photo'+('/text' if query else '')+'/status',response.status_code==200)
                    check('cached-photo-input-used',any(t.get('stage')=='Q4' and 'image' in t.get('vector_inputs',[]) for t in body['trace']))
                    check('cached-photo-exclusions',all(i['item_id'] in cat.items for i in body['results']))
                    check('no-provider-calls',body['ai']['provider_calls']==0)
                    RESULT['responses'].append({'name':'cached-photo-with-text' if query else 'cached-photo',
                        'input_fields':{'image':True,'query':bool(query)},'cache_source_sha256':sha(cache_file),'body':body})
        # Historical snapshot is copied into a disposable DB, never a real account.
        with tempfile.TemporaryDirectory(prefix='catalog-closet-') as directory:
            store=MemberStore(__import__('pathlib').Path(directory)/'test.sqlite3')
            _,member=store.authenticate('cleanup_test','isolated-test-password-123','test',True)
            original={'items':[{'item_id':'3913527','name':'과거 저장 브라','price':19000}],'total':19000,'remaining':1000}
            record=store.save(member['id'],'cleanup-snapshot-idempotent','test-hash','기존 저장본',original)
            live=current_status(svc,record)
            try:validate_items(svc,['3913527'],{})
            except MemberError as e:check('historical-edit-specific-reason',e.code=='saved_items_removed_from_outfit_catalog')
            else:raise AssertionError('historical edit admitted')
            reopened=MemberStore(store.path)
            check('sqlite-saved-snapshot-unchanged',reopened.get(member['id'],record['id'])['snapshot']==original)
            check('saved-detail-has-removal-reason',bool(live['current']['items'][0]['eligibility']['message']))
        save(OUT/'verification.json',RESULT)
        print(json.dumps({'checks':len(RESULT['checks']),'failed':sum(not c['passed'] for c in RESULT['checks']),'responses':len(RESULT['responses'])}))
    finally:
        await client.aclose();await internal.client.aclose()


if __name__=='__main__':
    with patch.dict(os.environ,candidate_environment()):
        asyncio.run(run())
