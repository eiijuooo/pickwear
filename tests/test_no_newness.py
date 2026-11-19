"""Date/age/flag changes are irrelevant, including legacy weight inputs."""
import copy,json,unittest
from pathlib import Path
from common.schema import RecommendRequest
from rec_models.bandit_store import BanditStore,Snapshot
from rec_models.recommend_service import RecommendService
from tests.test_recommend_core import fixture
from data_pipeline.persona_scores import score_items
from api_gateway.onboarding import analyze
from rec_models.profile import WEIGHT_NAMES


class NoNewnessTests(unittest.TestCase):
    def test_explanation_rejects_invented_newness_but_keeps_original_name(self):
        from api_gateway.explanation_evidence import validate_sentences,resolve
        from common.ai_gateway import AIInvalidOutput
        item={'name':'신상 셔츠','price':10000}
        original=['신상 셔츠의 가격은 10,000원입니다.']
        self.assertEqual(validate_sentences(original,[item],[None]),original)
        with self.assertRaises(AIInvalidOutput):
            validate_sentences(['신상 셔츠는 최신 상품입니다.'],[item],[None])
        self.assertEqual(resolve({'catalog_version':'old','items':{'id':{'code':'new_item'}}},'new',['id']),[None])

    def test_candidates_scores_ranks_ignore_dates_flags_legacy_weight(self):
        a=fixture();b=copy.deepcopy(a)
        for item in b.items.values():
            item.update(registered_at=None,item_age_days=-100,is_new_item=not item.get('is_new_item'))
        for cold in (True,False):
            request=RecommendRequest(user_id='fixed',top_n=4,record_impressions=False,
                recent_clicks=[] if cold else ['000'])
            old=RecommendService(a,BanditStore()).recommend(request,snapshot_override=Snapshot({}))
            new=RecommendService(b,BanditStore()).recommend(request.model_copy(update={'freshness_weight':5}),snapshot_override=Snapshot({}))
            fields=('item_id','rank','score','raw_score','candidate_score','score_components','candidate_components','rerank_components','exploration_components')
            self.assertEqual([{k:r.get(k) for k in fields} for r in old['recommendations']],
                             [{k:r.get(k) for k in fields} for r in new['recommendations']])
            self.assertEqual(len(new['applied_weights']),4)
            self.assertEqual(new['trace'][0]['ignored_fields'],['freshness_weight'])
            self.assertNotIn('freshness',str(new['applied_weights']))

    def test_registry_and_onboarding_legacy_answers_ignored(self):
        registry=json.loads(Path('persona/persona_registry.json').read_text(encoding='utf-8'))
        self.assertNotIn('newness_pref',registry['onboarding']['questions'])
        for p in registry['personas']:
            self.assertEqual(set(p['profile']),set(WEIGHT_NAMES))
            self.assertNotIn('is_new_item',str(p['rules']))
        base={'fit_pref':'regular','color_pref':'neutral','price_pref':'low'}
        a=analyze(base,registry,allow_ai=False)
        for value in ('new','basic','any'):
            actual=analyze({**base,'newness_pref':value},registry,allow_ai=False)
            self.assertEqual(actual.pop('ignored_fields'),['newness_pref'])
            self.assertEqual(a,actual)
