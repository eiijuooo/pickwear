import json,time,unittest
from api_gateway.explanation_evidence import snapshot,resolve,key,validate_sentences
from common.ai_gateway import Gateway,AIInvalidOutput
from common.ai_policy import AIPolicy,request_policy
from tests.test_ai_gateway import Ledger,CONFIG

class LocalAIUseTests(unittest.TestCase):
    def test_evidence_bound_to_user_request_version_and_items(self):
        row={'item_id':'001','reason':'session_interest_match','matches_session_interest':True,'score_components':{'weighted_base':.4}}
        saved=snapshot([row],'v1','stored')
        self.assertNotEqual(key('u','r'),key('v','r'))
        self.assertNotEqual(key('u','r'),key('u','s'))
        self.assertIsNotNone(resolve(saved,'v1',['001'])[0])
        self.assertEqual(resolve(saved,'v2',['001']),[None])
        self.assertEqual(resolve(saved,'v1',['002']),[None])
        row['matches_session_interest']=False
        self.assertEqual(snapshot([row],'v1','stored')['items'],{})

    def test_no_evidence_does_not_invent_personalization(self):
        item={'name':'셔츠','price':10000}
        for text in ['취향에 맞는 셔츠입니다.','착용감이 편안합니다.','할인율은 90%입니다.','한 문장입니다. 또 문장입니다.']:
            with self.assertRaises(AIInvalidOutput):validate_sentences([text],[item],[None])
        self.assertEqual(validate_sentences(['셔츠는 10,000원입니다.'],[item],[None]),['셔츠는 10,000원입니다.'])

    def test_invalid_generated_claim_not_cached_and_journal_has_no_input(self):
        ledger=Ledger();calls=[];gateway=Gateway(ledger,{**CONFIG,'AI_RUN_ID':'local-use-test'},lambda *a:calls.append(1) or ['편안한 소재입니다.'])
        policy=AIPolicy('audit-request',frozenset(['A5']),time.time()+5,1)
        with self.assertLogs('uvicorn.error',level='INFO') as logs,request_policy(policy):
            with self.assertRaises(AIInvalidOutput):gateway.complete_list('private-user-input',1,120,lambda v:validate_sentences(v,[{'name':'옷','price':1}],[None]))
        joined=' '.join(logs.output)
        self.assertIn('audit-request',joined);self.assertIn('local-use-test',joined)
        self.assertNotIn('private-user-input',joined);self.assertNotIn(CONFIG['LLM_API_KEY'],joined)
        self.assertFalse(any(k.startswith('cache:') for k in ledger.values))

    def test_prompt_version_separates_old_cache_and_success_reuses_new(self):
        ledger=Ledger();calls=[];g=Gateway(ledger,CONFIG,lambda *a:calls.append(1) or ['상품 안내입니다.'])
        with request_policy(AIPolicy('cache-v2',frozenset(['A5']),time.time()+5,2)):
            g.complete_list('old',1,120);g.complete_list('verified-reason-v2',1,120);g.complete_list('verified-reason-v2',1,120)
        self.assertEqual(len(calls),2)
        self.assertEqual(len([k for k in ledger.values if k.startswith('cache:')]),2)
