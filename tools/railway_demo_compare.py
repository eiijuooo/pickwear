"""Offline comparison using real successful vectors, published data and browser responses.

No provider, Redis, gateway or operational state is contacted. This is not local HTTP E2E.
"""
import base64
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common import ai_gateway
from common.schema import RerankRequest
from rec_models.catalog import RecCatalog
from rec_models.profile import prepare,persona_fit
from rec_models.candidate_service import base_row
from rec_models.ranking_service import rank
from search_engine.engine import SearchEngine
from search_engine.config import DEFAULT_MODES
from search_engine.retrieval import category_match,color_match,cross_similarity
from api_gateway.service import BLEND_BASE,BLEND_RANGE,INTENT_BONUS
from api_gateway.outfit import swap_outfit

BASE=ROOT/'tmp/railway-20261123/demo-final'
PHOTO=Path('C:/Users/오하은/Pictures/Screenshots/테스트 바지.png')
TOLERANCE=1e-6


def read(name):return json.loads((BASE/name).read_text(encoding='utf-8'))


class SuccessfulVectorReplay:
    embedding_source='recorded_success_vector'
    def __init__(self,vectors):self.vectors=vectors
    def embed_text(self,text):
        assert text=='카키 바지 주말 산책'
        return self.vectors['text_embedding']
    def embed_image(self,image):
        assert image==PHOTO.read_bytes()
        return self.vectors['photo_embedding']
    def complete_json(self,*args):
        # Reproduce observed failed A4 semantics, not a synthetic successful intent.
        raise ai_gateway.AIUnavailable('recorded_remote_search_a4_timeout')


def compare_search(catalog,cached):
    engine=SearchEngine(catalog,DEFAULT_MODES,SuccessfulVectorReplay(cached['vectors']),ai_disabled=False)
    result=[]
    for phase in ('text','combined'):
        record=next(r for r in read(phase+'/verification.json')['responses'] if r['path']=='/api/personalized-search')
        actual=record['body'];params=record['request']
        payload={k:params[k] for k in ('query','top_k')}
        payload['target_audience']=None if params['target_audience']=='all' else params['target_audience']
        if phase=='combined':payload['image_base64']=base64.b64encode(PHOTO.read_bytes()).decode()
        local=engine.search(payload)
        ids=[r['item_id'] for r in actual['similarity_results']]
        rows=[]
        for position,(a,b) in enumerate(zip(actual['similarity_results'],local['results']),1):
            rows.append({'rank':position,'railway':a['item_id'],'local':b['item_id'],
                'name':a['name'],'price':a['price'],'color':a['color'],'category':a['category_l2'],
                'railway_score':a['score'],'local_score':b['score'],'difference':abs(a['score']-b['score'])})
        same=ids==[r['item_id'] for r in local['results']]
        result.append({'phase':phase,'request_id':actual['request_id'],
            'scope':'local pure search execution using Railway successful vectors; not independent local AI/HTTP',
            'catalog':catalog.version,'mode':local['search_mode'],'same_conditions':local['parsed_query']==actual['parsed_query'],
            'same_order':same,'count':len(rows),'max_score_difference':max(r['difference'] for r in rows),'rows':rows})
        assert same and local['parsed_query']==actual['parsed_query'] and max(r['difference'] for r in rows)<TOLERANCE
    return result


def compare_personal(catalog):
    evidence=read('personal-outfit/verification.json')
    output=[]
    for entry in evidence['profiles']:
        response=entry['response'];similar=response['similarity_results'];personal=response['personalized_results']
        key=entry['key'];request=RerankRequest(user_id=evidence['user'],top_n=len(similar),
            persona_scores={key:100},target_audience='men',recent_clicks=[],session_interest={},
            candidates=[{'item_id':i['item_id'],'score':i['score']}for i in similar],record_impressions=False)
        profile=prepare(request,catalog.registry);fits=persona_fit(catalog,profile['ratios'],[i['item_id']for i in similar])
        candidates=[]
        for i in similar:
            row=base_row(i['item_id'],fits[i['item_id']])
            row.update(candidate_score=i['score'],candidate_reason='search_candidate',
                matches_query_intent=False,matches_query_avoid=False)
            candidates.append(row)
        ranking,_=rank(candidates,catalog,request,profile)
        by={r['item_id']:r for r in ranking};searchmax=max(i['score']for i in similar);personalmax=max(r['raw_score']for r in ranking)
        weight=BLEND_BASE+BLEND_RANGE*0.7
        remote={r['item_id']:r for r in personal}
        rows=[]
        for candidate in similar:
            item=catalog.items[candidate['item_id']];local=by[item['item_id']];actual=remote[item['item_id']]
            intent=INTENT_BONUS if category_match(item,response['parsed_query'],DEFAULT_MODES) and color_match(item,response['parsed_query'],DEFAULT_MODES) else 0
            score=(1-weight)*candidate['score']/searchmax+weight*local['raw_score']/personalmax+intent
            rows.append({'item_id':item['item_id'],'name':item['name'],'price':item['price'],
                'discount_rate':item['discount_rate'],'material':item['material'],
                'published_persona_fit':fits[item['item_id']],
                'persona_norm':actual['personal_components']['persona_norm'],
                'local_personal_score':local['raw_score'],'railway_personal_score':actual['personal_score'],
                'local_combined_score':score,'railway_combined_score':actual['combined_score'],
                'difference':abs(score-actual['combined_score'])})
        rows.sort(key=lambda r:(-r['local_combined_score'],r['item_id']))
        assert [r['item_id']for r in rows]==[r['item_id']for r in personal]
        assert max(r['difference']for r in rows)<TOLERANCE
        output.append({'profile':key,'same_candidate_ids':[i['item_id']for i in similar],
            'rows':rows,'personalization_weight_input':0.7,'actual_personal_blend':weight,
            'stored_target':'men','stored_fit':'regular','query':'','budget':200000,
            'comparison_scope':'R3 and Q8 pure score replay on identical 12 candidates; not a new live local recommendation',
            'exploration_note':'All 12 input candidates remain in both responses. Q8 sorts by raw R3 scores; R5 UCB/selection order does not change these scores.'})
    assert output[0]['same_candidate_ids']==output[1]['same_candidate_ids']
    return output


def compare_swap(catalog,cached):
    actual=read('personal-outfit/verification.json')
    request=next(r['request']for r in actual['responses']if r['path']=='/api/outfit/swap')
    snapshot=cached['outfit_pool'];assert snapshot and snapshot['catalog_version']==catalog.version
    pools=snapshot['pools']
    ids=list(dict.fromkeys(request['item_ids']+[r['item_id']for r in pools[request['swap_slot']]]))
    valid=[i for i in ids if i in catalog.positions][:20]
    matrix=cross_similarity(catalog,valid)['similarities']
    local=swap_outfit(catalog.items,pools,request,snapshot['parsed_query'],DEFAULT_MODES,matrix)
    a=actual['swap']['alternatives'];b=local['alternatives']
    rows=[{'item_id':x['item_id'],'railway_total':x['set_total_price'],'local_total':y['set_total_price'],
        'railway_delta_price':x['delta_price'],'local_delta_price':y['delta_price'],
        'railway_score':x['set_score'],'local_score':y['set_score']}for x,y in zip(a,b)]
    assert [i['item_id']for i in a]==[i['item_id']for i in b]
    assert all(r['railway_total']==r['local_total'] and r['railway_delta_price']==r['local_delta_price'] and abs(r['railway_score']-r['local_score'])<TOLERANCE for r in rows)
    return {'scope':'same recorded Railway pool, local published matrix and pure swap; not independent full local outfit candidate generation',
        'same_order':True,'request':request,'rows':rows}


def main():
    cached=read('cached-inputs.json')
    with patch.object(socket.socket,'connect',side_effect=AssertionError('network forbidden')),patch('socket.create_connection',side_effect=AssertionError('network forbidden')):
        catalog=RecCatalog(ROOT/'data',ROOT/'persona/persona_registry.json')
        assert catalog.version=='v20261119-2200'
        result={'scope':'OFFLINE real-response/vector replay with networking blocked; no local Docker restart, AI or operational writes',
            'search':compare_search(catalog,cached),'personalization':compare_personal(catalog),'swap':compare_swap(catalog,cached)}
        explained=next(r for r in read('explain/verification.json')['responses']if r['path']=='/api/explain-results')
        key=explained['request']['item_ids'][0];item=catalog.items[key]
        result['a5_basis']={'item':{k:item[k]for k in ('item_id','name','price','color','category_l2','material')},
            'text':explained['body']['reasons'],'evidence':explained['body']['evidence']}
        cache=read('onboarding-cache/verification.json')
        response=next(r['body']for r in cache['responses']if r['path']=='/api/onboarding' and r['request'].get('description'))
        result['onboarding_cache_correction']={'original_test_assertion_failed':True,
            'cause':'test expected lower-level ai.records cache; actual gateway onboarding_cache intercepted it',
            'request_id':response['request_id'],'application_cache_hit':any(t['stage']=='onboarding_cache' and t['status']=='hit'for t in response['trace']),
            'provider_calls':response['ai']['provider_calls'],'scores_equal':response['persona_scores']==read('onboarding/verification.json')['restored']['features']['persona_scores']}
    with (BASE/'quality-comparison.json').open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'search':[{'phase':r['phase'],'same_order':r['same_order'],'max_score_difference':r['max_score_difference']}for r in result['search']],
        'personalization_profiles':len(result['personalization']),'swap_same_order':result['swap']['same_order'],'onboarding_cache':result['onboarding_cache_correction']}))


if __name__=='__main__':main()
