"""Offline comparison against the unchanged base with real published inputs.

No service is started or contacted. Existing successful vectors are replayed;
keyword recovery runs the current gateway/search/recommend functions in memory.
"""
import asyncio
import base64
import copy
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import httpx
from unittest.mock import patch
from fastapi.encoders import jsonable_encoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.railway_demo_compare import SuccessfulVectorReplay, compare_personal, compare_swap
from common.schema import RerankRequest
from rec_models.catalog import RecCatalog
from rec_models.bandit_store import Snapshot
from rec_models.recommend_service import RecommendService
from search_engine.engine import SearchEngine
from search_engine.filters import rank_candidates
from search_engine.config import DEFAULT_MODES
from api_gateway.service import GatewayService, Work
from api_gateway.transport import InternalClient

BASE_COMMIT = 'b1066da17f466a3cc1f2e616a80c375bdf36533e'
OUT = ROOT / 'tmp/v1-search-guidance-20261124'
RECORDS = ROOT / 'tmp/railway-20261123/demo-final'


def read(path): return json.loads(path.read_text(encoding='utf-8'))
def digest(value): return hashlib.sha256(json.dumps(jsonable_encoder(value), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def compare(catalog, fixtures, cached):
    old_source = subprocess.check_output(['git', 'show', BASE_COMMIT + ':search_engine/filters.py'], cwd=ROOT).decode()
    old_namespace = {}
    exec(compile(old_source, 'preserved-base-filters.py', 'exec'), old_namespace)
    engine = SearchEngine(catalog, DEFAULT_MODES, SuccessfulVectorReplay(cached['vectors']), ai_disabled=False)
    photo = base64.b64encode((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes()).decode()
    report = []
    for phase in ('text', 'photo', 'combined'):
        original = fixtures[phase]
        payload = {'query': '' if phase == 'photo' else '카키 바지 주말 산책', 'top_k': 12,
                   'target_audience': 'men' if phase == 'photo' else None}
        if phase != 'text': payload['image_base64'] = photo
        with patch('search_engine.engine.rank_candidates', old_namespace['rank_candidates']):
            before = engine.search(payload)
        after = engine.search(payload)
        for field in ('results', 'parsed_query', 'search_mode', 'degraded'):
            assert before[field] == after[field], (phase, field)
        assert [i['item_id'] for i in original['similarity_results']] == [i['item_id'] for i in after['results']]
        assert all(abs(a['score']-b['score']) < 1e-6 for a,b in zip(original['similarity_results'],after['results']))
        conditions = next(t for t in after['trace'] if t['stage']=='Q6')['conditions']
        # Add only newly computed metadata to copies; preserve every original result value.
        targets = [original] + list(fixtures['profiles'].values()) if phase=='photo' else [original]
        for target in targets:
            next(t for t in target['trace'] if t['stage']=='Q6')['conditions'] = copy.deepcopy(conditions)
        report.append({'phase':phase, 'before_after_exact':True, 'core_sha256':digest({k:after[k] for k in ('results','parsed_query','search_mode','degraded')}),
            'candidate_ids':[i['item_id'] for i in after['results']], 'conditions':conditions,
            'matches_recorded_railway_order':True, 'request_id':original['request_id']})
    return report


async def keyword_fixture(catalog):
    class State:
        def get(self, key): return None
    class Features:
        def read(self, user):
            return {'recent_clicks':[], 'session_interest':{}, 'persona_scores':{'quality':100},
                    'feature_version':1,'preferences':{'target_audience':'men','preferred_fit':'regular'}}
        def impressions(self,*args): return 0
    class Bandit:
        def snapshot(self, keys): return Snapshot({})
    engine = SearchEngine(catalog, ai_disabled=True)
    rec = RecommendService(catalog, Bandit())
    class Client:
        async def call(self,url,path,payload,*args,**kwargs):
            if path=='/search': return engine.search(payload)
            assert path=='/rerank-candidates'
            return rec.recommend(RerankRequest.model_validate(payload), rerank_only=True)
    service = GatewayService(catalog, read(ROOT/'persona/persona_registry.json'), State(), None, Client())
    service.features = Features()
    work = Work('isolated-keyword-recovery')
    with patch('api_gateway.service.ai_gateway.configuration',return_value={'AI_DISABLED':'1'}):
        result = await service.search({'user_id':'isolated','query':'바지','top_k':12,
            'target_audience':'men','personalization_weight':.7}, work, personalized=True)
    assert result['search_mode']=='keyword' and len(result['similarity_results'])==12
    return {**result,'trace':work.pipe.trace,'request_id':work.request_id,'catalog_version':catalog.version}


async def main():
    fixtures = read(OUT/'fixtures.json')
    cached = read(RECORDS/'cached-inputs.json')
    # Asyncio's Windows self-pipe is created before these guards. All task network
    # entry points, including DNS, are denied; in-process model code is used only.
    with patch('socket.getaddrinfo',side_effect=AssertionError('network forbidden')), \
         patch.object(socket.socket,'connect',side_effect=AssertionError('network forbidden')):
        catalog = RecCatalog(ROOT/'data',ROOT/'persona/persona_registry.json')
        report = {'scope':'offline same-input execution; recorded vectors; no provider/Redis/operational requests',
            'base_commit':BASE_COMMIT,'catalog':catalog.version,'search':compare(catalog,fixtures,cached),
            'personalization':compare_personal(catalog),'swap':compare_swap(catalog,cached)}
        fixtures['keyword'] = await keyword_fixture(catalog)
        fixtures['keyword_scope'] = 'isolated current gateway/search/rec functions, AI OFF, memory state; not historical Railway response'
        report['keyword'] = {'mode':fixtures['keyword']['search_mode'],
            'count':len(fixtures['keyword']['personalized_results']), 'provider_calls':0}
    # Verify that augmenting Q6 metadata has not changed recorded product arrays.
    original = read(OUT/'fixtures.json')
    for key in ('text','combined','photo'):
        for field in ('similarity_results','personalized_results','parsed_query','search_mode'):
            assert original[key][field] == fixtures[key][field]
    report['recorded_arrays_preserved'] = True
    (OUT/'fixtures-after.json').write_text(json.dumps(jsonable_encoder(fixtures),ensure_ascii=False),encoding='utf-8')
    (OUT/'offline-comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'search':[{'phase':r['phase'],'exact':r['before_after_exact']}for r in report['search']],
        'profiles':len(report['personalization']), 'swap':report['swap']['same_order'],'provider_calls':0}))


async def transport_compare():
    namespace = {}
    source = subprocess.check_output(['git','show',BASE_COMMIT+':api_gateway/transport.py'],cwd=ROOT).decode()
    exec(compile(source,'preserved-base-transport.py','exec'),namespace)
    result = {}
    for name, klass in [('before',namespace['InternalClient']),('after',InternalClient)]:
        calls = []
        async def handler(request):
            allowed = request.headers['x-ai-allow']; calls.append(allowed)
            return httpx.Response(503,json={'catalog_version':'v','error':'image_embedding_unavailable',
                'trace':[{'stage':'Q4','status':'fallback','failure_reason':'ai_call_limit' if allowed=='1' else 'ai_not_allowed'}]})
        client=klass();await client.client.aclose()
        client.client=httpx.AsyncClient(transport=httpx.MockTransport(handler),trust_env=False)
        try:
            await client.call('http://isolated','/search',{},'v','isolated',3)
            raise AssertionError('failure must not become success')
        except RuntimeError as error:
            result[name]={'internal_requests':len(calls),'ai_allowed_headers':calls,
                'exception':type(error).__name__,'message':str(error),'details':getattr(error,'details',None)}
        finally:await client.client.aclose()
    assert result['before']['internal_requests']==2 and result['before']['details'] is None
    assert result['after']['internal_requests']==1 and result['after']['details']['trace'][0]['failure_reason']=='ai_call_limit'
    (OUT/'transport-comparison.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__': asyncio.run(transport_compare() if '--transport-only' in sys.argv else main())
