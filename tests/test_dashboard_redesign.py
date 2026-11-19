import csv,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from api_gateway.admin_catalog import flagged_page,coverage
from api_gateway.human_verification import read_review,REQUIRED
from api_gateway.onboarding import analyze
from api_gateway.admin_reports import report
from dashboard.outfit_state import install,seen_key,add_seen
from common.admin_schema import PreviewRequest
from common.schema import RecommendRequest
from rec_models.admin_preview import PreviewSessions,PreviewError
from rec_models.bandit_store import Snapshot
from rec_models.recommend_service import RecommendService
from tests.test_recommend_core import fixture

class DashboardRedesignTests(unittest.TestCase):
    def test_flagged_pages_string_order_no_duplicates(self):
        rows=[{'item_id':str(i),'name':'x'} for i in range(47)]
        value={'_flagged_all':rows,'flagged_items':rows[:20]}
        pages=[flagged_page(value,p) for p in (1,2,3)]
        ids=[r['item_id'] for page in pages for r in page['items']]
        self.assertEqual(ids,sorted(str(i) for i in range(47)))
        self.assertEqual([len(p['items']) for p in pages],[20,20,7])
        self.assertEqual(pages[0]['total'],47)
    def test_flagged_invalid(self):
        for page in (0,-1,2):
            with self.assertRaises(ValueError):flagged_page({'flagged_items':[]},page)
    def test_coverage_empty_unknown(self):self.assertIsNone(coverage(0,0,'x')['value'])
    def test_review_missing_not_zero(self):
        value=read_review(None,'v');self.assertEqual(value['status'],'unverified');self.assertIsNone(value['value'])
    def test_review_invalid_empty_and_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'review.csv';p.write_text('wrong\n')
            self.assertEqual(read_review(p,'v')['status'],'invalid')
            fields=sorted(REQUIRED)
            def save(rows):
                with p.open('w',newline='') as f:
                    writer=csv.DictWriter(f,fields);writer.writeheader();writer.writerows(rows)
            save([]);self.assertEqual(read_review(p,'v')['status'],'no_samples')
            base=dict(catalog_version='v',attribute='color',reviewer='unit',reviewed_at='2026-11-17T00:00:00Z',verification_version='r1')
            rows=[dict(base,item_id='01',correct='true'),dict(base,item_id='02',correct='false')];save(rows)
            result=read_review(p,'v');self.assertEqual(result['value'],.5);self.assertEqual(result['denominator'],2)
            save(rows+rows[:1]);self.assertEqual(read_review(p,'v')['status'],'invalid')
    def test_preview_frozen_no_write_and_same_existing_calculation(self):
        cat=fixture();bandit=Mock();bandit.snapshot_catalog.return_value=Snapshot({},0,True)
        service=RecommendService(cat,bandit);sessions=PreviewSessions()
        req=PreviewRequest(preview_id='unit',top_n=4,persona_scores={'alpha':1.0})
        a=sessions.execute(service,req);b=sessions.execute(service,req)
        def scores(result):return [(r['item_id'],r['raw_score'],r['score']) for r in result['recommendations']]
        self.assertEqual(scores(a),scores(b));self.assertEqual(bandit.snapshot_catalog.call_count,1);bandit.record_impressions.assert_not_called()
        plain=service.recommend(RecommendRequest(user_id='unit',top_n=4,persona_scores={'alpha':1.0},record_impressions=False),snapshot_override=Snapshot({},0,True))
        self.assertEqual(scores(a),scores(plain))
        self.assertEqual(a['trace'][-1]['impressions_owner'],'none_admin_preview')
        sessions.execute(service,req.model_copy(update={'snapshot_id':a['snapshot']['snapshot_id'],'refresh_snapshot':True}))
        self.assertEqual(bandit.snapshot_catalog.call_count,2)
        with self.assertRaises(PreviewError):sessions.execute(service,req.model_copy(update={'snapshot_id':a['snapshot']['snapshot_id']}))
    def test_preview_unavailable_is_not_available_empty(self):
        bandit=Mock();bandit.snapshot_catalog.return_value=Snapshot({},available=False)
        result=PreviewSessions().execute(RecommendService(fixture(),bandit),PreviewRequest(preview_id='x'))
        self.assertFalse(result['snapshot']['available']);self.assertIn('redis',result['degraded'])
    def test_compare_hit_and_ai_disabled_no_calls(self):
        registry=json.loads(Path('persona/persona_registry.json').read_text(encoding='utf-8'))
        with patch('common.ai_gateway.complete_json',side_effect=AssertionError('no AI')):
            a=analyze({'description':'출근'},registry,details=True)
            b=analyze({'description':'잔잔한 공기의 인상'},registry,details=True,allow_ai=False)
        self.assertTrue(a['keyword_hits']);self.assertFalse(a['ai_eligible']);self.assertEqual(b['rule_scores'],b['final_scores'])
    def test_compare_valid_and_timeout_output(self):
        from common.ai_gateway import AIUnavailable
        registry=json.loads(Path('persona/persona_registry.json').read_text(encoding='utf-8'))
        generated={p['key']:0 for p in registry['personas']};generated[next(iter(generated))]=100
        with patch('common.ai_gateway.complete_json',return_value=generated):
            result=analyze({'description':'잔잔한 공기의 인상'},registry,details=True)
        self.assertEqual(result['source'],'rule+ai');self.assertEqual(sum(result['final_scores'].values()),100)
        with patch('common.ai_gateway.complete_json',side_effect=AIUnavailable('timeout')):
            result=analyze({'description':'잔잔한 공기의 인상'},registry,details=True)
        self.assertEqual(result['ai_fallback'],'timeout');self.assertEqual(result['final_scores'],result['rule_scores'])
    def test_anchor_install_and_per_slot_seen(self):
        state={};install(state,{'sets':[]},{'anchor_item_id':'01','budget':100})
        add_seen(state,0,'top',[{'item_id':'02'}]);add_seen(state,0,'top',[{'item_id':'02'}])
        self.assertEqual(state['outfit_seen'][seen_key(state,0,'top')],['02'])
        self.assertNotIn(seen_key(state,1,'top'),state['outfit_seen']);self.assertNotIn(seen_key(state,0,'bottom'),state['outfit_seen'])
        state['swap']={'old':True};install(state,{'sets':[]},{'anchor_item_id':'03','budget':200})
        self.assertEqual(state['outfit_input']['anchor_item_id'],'03');self.assertEqual(state['outfit_seen'],{});self.assertNotIn('swap',state)
    def test_observation_dedup_and_input_error_not_dependency(self):
        from api_gateway.observations import record
        from types import SimpleNamespace
        operations=[]
        class Pipeline:
            def __getattr__(self,name):return lambda *a,**k:operations.append((name,a,k))
        class State:
            def key(self,k):return k
            def run(self,build):build(Pipeline())
        trace=[{'stage':'Q3','status':'fallback','note':'ai_call_limit'},
               {'stage':'Q3','status':'fallback','note':'ai_call_limit'},
               {'stage':'input','status':'failed','source':'rule'},
               {'stage':'rec','status':'failed','source':'fallback','note':'dependency_unavailable'}]
        work=SimpleNamespace(pipe=SimpleNamespace(trace=trace),degraded={'rec'})
        record(State(),'/api/search',work,None)
        fallback=[args for name,args,k in operations if name=='hincrby' and args[0].endswith(':fallback')]
        self.assertEqual(len(fallback),2)
        self.assertEqual({args[1] for args in fallback},{'policy:Q3','dependency:rec'})
        self.assertTrue(any(args[1]=='ai_unknown_responses' for name,args,k in operations if name=='hincrby'))

    def test_compare_cache_and_invalid_output_offline(self):
        import time
        from common.ai_gateway import Gateway,AIInvalidOutput
        from common.ai_policy import AIPolicy,request_policy
        from tests.test_ai_gateway import Ledger,CONFIG
        registry=json.loads(Path('persona/persona_registry.json').read_text(encoding='utf-8'))
        value={p['key']:0 for p in registry['personas']};value[next(iter(value))]=100
        calls=[];gateway=Gateway(Ledger(),CONFIG,lambda *args:calls.append(args) or value)
        policy=AIPolicy('offline',frozenset(['A4']),time.time()+5,1)
        with request_policy(policy),patch('common.ai_gateway.complete_json',gateway.complete_json):
            first=analyze({'description':'잔잔한 공기의 인상'},registry,details=True)
            second=analyze({'description':'잔잔한 공기의 인상'},registry,details=True)
        self.assertEqual(len(calls),1);self.assertEqual(first,second);self.assertEqual(policy.records[-1]['status'],'cache')
        with patch('common.ai_gateway.complete_json',side_effect=AIInvalidOutput('schema_invalid')):
            value=analyze({'description':'잔잔한 공기의 인상'},registry,details=True)
        self.assertEqual(value['final_scores'],value['rule_scores']);self.assertEqual(value['source'],'rule')

    def test_swap_score_delta_uses_current_same_context(self):
        from tests.test_outfit import fixture as outfit_fixture,build,PARAM
        from api_gateway.outfit import swap_outfit
        items,rows=outfit_fixture();built=build(items,rows);ids=[r['item_id'] for r in built['sets'][0]]
        result=swap_outfit(items,built['_pools'],dict(PARAM,item_ids=ids,swap_slot='bottom'))
        self.assertTrue(result['alternatives'])
        for row in result['alternatives']:
            self.assertAlmostEqual(row['delta_set_score'],row['set_score']-result['current_set_components']['set_score'])
        self.assertEqual([r['set_score'] for r in result['alternatives']],sorted([r['set_score'] for r in result['alternatives']],reverse=True))

    def test_report_timezone_and_embedded_ab(self):
        with tempfile.TemporaryDirectory() as d:
            for name,stamp in [('ab-old','2026-11-17T10:00:00+09:00'),('m6-new','2026-11-17T02:00:00+00:00')]:
                p=Path(d)/name;p.mkdir();(p/'metadata.json').write_text(json.dumps(dict(schema_version=1,completed=True,catalog_version='v',finished_kst=stamp)))
                (p/'ab.json').write_text(json.dumps({'value':name}))
            self.assertEqual(report(d,'ab')['run_id'],'m6-new')
if __name__=='__main__':unittest.main()
