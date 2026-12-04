import importlib.util
from pathlib import Path
import time
import unittest
from unittest.mock import MagicMock, patch
from pydantic import ValidationError
from common.schema import PublicSearchRequest, RecommendRequest, RerankRequest
from common.ai_gateway import Gateway, ProviderResult, key_status, AIUnavailable
from common.ai_policy import AIPolicy, request_policy
from rec_models.recommend_service import RecommendService
from rec_models.bandit_store import Snapshot
from search_engine.retrieval import keyword_candidates
from search_engine.query_parser import parse_details
from search_engine.config import DEFAULT_MODES
from tests.test_recommend_core import fixture
from tests.test_search_core import item
from tests.test_ai_gateway import Ledger, CONFIG
from types import SimpleNamespace

BASE=Path(__file__).resolve().parents[1]/'evaluation/reports/m4_followup/baseline_code'

def legacy(relative):
    spec=importlib.util.spec_from_file_location('baseline_'+relative.stem,BASE/relative)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class FollowupTests(unittest.TestCase):
    def test_installed_sdk_structured_minimal_options_and_response_metadata(self):
        client=MagicMock();client.__enter__.return_value=client
        client.models.generate_content.return_value=SimpleNamespace(text='{"value":"ok"}',model_version='gemini-3.6-flash',usage_metadata=SimpleNamespace(total_token_count=7))
        gateway=Gateway(Ledger(),{**CONFIG,'GENERATION_MODEL':'gemini-3.6-flash','GENERATION_THINKING_LEVEL':'MINIMAL'})
        schema={'type':'object','properties':{'value':{'type':'string'}}}
        with patch('google.genai.Client',return_value=client) as factory:
            result=gateway.provider_call('generate','gemini-3.6-flash','extract',schema,1.2)
        options=client.models.generate_content.call_args.kwargs['config']
        self.assertEqual(options.thinking_config.thinking_level.value,'MINIMAL')
        self.assertFalse(options.thinking_config.include_thoughts)
        self.assertEqual(options.response_json_schema,schema)
        self.assertEqual(factory.call_args.kwargs['http_options'].retry_options.attempts,1)
        self.assertEqual(result.metadata['usage']['total_token_count'],7)
        self.assertEqual(result.metadata['response_model'],'gemini-3.6-flash')

    def test_fixed_gender_candidates_include_unisex_all_includes_every_gender(self):
        from common.schema import ParsedQuery
        from search_engine.filters import rank_candidates
        catalog=SimpleNamespace(items={g:item(g,gender=g) for g in ('men','women','unisex')})
        candidates=[{'item_id':g,'vector_score':1,'keyword_score':1} for g in catalog.items]
        for target,expected in [('all',{'men','women','unisex'}),('men',{'men','unisex'}),('women',{'women','unisex'})]:
            parsed=ParsedQuery(raw='',gender=None if target=='all' else target).model_dump()
            rows,trace=rank_candidates(candidates,catalog,parsed,DEFAULT_MODES,len(expected),'vector')
            self.assertEqual({row['item_id'] for row in rows},expected)
            self.assertEqual(trace['relaxed'],[])

    def test_public_audience_is_not_product_gender(self):
        for audience in ('all','men','women'):
            self.assertEqual(PublicSearchRequest(query='셔츠',target_audience=audience).target_audience,audience)
        with self.assertRaises(ValidationError):PublicSearchRequest(query='셔츠',target_audience='unisex')

    def test_keyword_scores_and_order_match_preserved_implementation(self):
        old=legacy(Path('search_engine/retrieval.py'))
        catalog=SimpleNamespace(items={str(i):item(str(i),curation_reasons=['color_mismatch'] if i%2 else [],has_embedding=i%3!=0) for i in range(12)})
        for query in ('검정 와이드 슬랙스','여름 반팔 티셔츠','검정 후드','츄리닝 5만원 이하'):
            parsed,spans=parse_details(query)
            for mode in ('filter','soft','off'):
                modes={**DEFAULT_MODES,'COLOR_MAIN':mode}
                self.assertEqual(keyword_candidates(catalog,parsed,spans,modes),old.keyword_candidates(catalog,parsed,spans,modes))

    def test_fixed_snapshot_recommend_and_rerank_scores_unchanged(self):
        old=legacy(Path('rec_models/recommend_service.py'))
        catalog=fixture();store=MagicMock()
        store.snapshot.return_value=Snapshot({'000':{'impressions':5,'reward':2}},total=5)
        store.record_impressions.return_value=True
        current=RecommendService(catalog,store);baseline=old.RecommendService(catalog,store)
        for persona in (None,*catalog.registry):
            for clicks in ([],['000']):
                request=RecommendRequest(user_id='fixed',persona_hint=persona,recent_clicks=clicks,top_n=4,record_impressions=False)
                expected=baseline.recommend(request)['recommendations']
                self.assertEqual(current.recommend(request)['recommendations'],expected)
                self.assertEqual(current.recommend(request)['recommendations'],expected)
                request=RerankRequest(**request.model_dump(),candidates=[{'item_id':'001','score':.7},{'item_id':'004','score':.3}])
                self.assertEqual(current.recommend(request,True)['recommendations'],baseline.recommend(request,True)['recommendations'])

    def test_upstream_redis_hint_is_request_scoped_and_recovers(self):
        store=MagicMock();store.snapshot.return_value=Snapshot({});store.record_impressions.return_value=True
        service=RecommendService(fixture(),store);request=RecommendRequest(user_id='fixed',top_n=3)
        value=service.recommend(request,redis_available=False)
        store.snapshot.assert_not_called();store.record_impressions.assert_not_called()
        self.assertIn('redis',value['degraded'])
        value=service.recommend(request)
        store.snapshot.assert_called_once();self.assertEqual(value['degraded'],[])

    def test_generation_model_prompt_schema_mode_cache_separation(self):
        ledger=Ledger();calls=[];schema={'type':'object','properties':{'value':{'type':'string'}},'required':['value'],'additionalProperties':False}
        def provider(*args):
            calls.append(args);return ProviderResult({'value':'ok'},{'requested_model':args[1],'response_model':args[1],'usage':{'total_token_count':3}})
        for index,(model,prompt,shape) in enumerate([('gemini-3.1-flash-lite','p',schema),('gemini-3.6-flash','p',schema),('gemini-3.6-flash','p2',schema),('gemini-3.6-flash','p2',{**schema,'description':'new schema'})]):
            gateway=Gateway(ledger,{**CONFIG,'GENERATION_MODEL':model},provider)
            with request_policy(AIPolicy(str(index),frozenset(['A4']),time.time()+5,2)):
                self.assertEqual(gateway.invoke('A4','json',prompt,shape,lambda x:x),{'value':'ok'})
                gateway.invoke('A4','json',prompt,shape,lambda x:x)
        self.assertEqual(len(calls),4)
        with request_policy(AIPolicy('off',frozenset(['A4']),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):Gateway(ledger,{**CONFIG,'AI_DISABLED':'1'},provider).invoke('A4','json','p',schema,lambda x:x)
        self.assertEqual(len(calls),4)
        self.assertEqual([key_status(x) for x in (None,'','example','isolated-valid-test')],['missing','empty','example','present'])
