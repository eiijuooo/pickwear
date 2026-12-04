import json,tempfile,unittest
from pathlib import Path
from api_gateway.admin import authorized
from api_gateway.admin_metrics import ratio
from api_gateway.admin_reports import report
from ct_pipeline.rules import alerts
from simulator.main import click_weights
from common.operator_client import OperatorClient
import httpx


class AdminTests(unittest.TestCase):
    def test_empty_admin_never_authorized(self):
        self.assertFalse(authorized('', ''));self.assertFalse(authorized(None,None))
    def test_admin_exact_match(self):
        self.assertTrue(authorized('token','token'));self.assertFalse(authorized('wrong','token'))
    def test_whitespace_token_is_empty(self):self.assertFalse(authorized('   ','   '))
    def test_no_observations_unknown(self):self.assertIsNone(ratio(0,0)['value'])
    def test_failure_denominator(self):self.assertEqual(ratio(2,5)['value'],.4)
    def test_alert_equal_boundaries_do_not_fire(self):
        stats={'latency':{'x':{'p95_ms':300}},'cache_hit_rate':{'value':.2},'ai_failure_rate':{'value':.3},'image_errors':50}
        self.assertEqual(alerts(stats),[])
    def test_alert_strict_violations(self):
        stats={'latency':{'x':{'p95_ms':301}},'cache_hit_rate':{'value':.19},'ai_failure_rate':{'value':.31},'image_errors':51}
        self.assertEqual(len(alerts(stats)),4)
    def test_unknown_is_not_alert(self):
        self.assertEqual(alerts({'cache_hit_rate':{'value':None},'ai_failure_rate':{'value':None}}),[])
    def test_report_atomic_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name,complete,date in [('m6-old',True,'1'),('m6-new',False,'3'),('m6-other-host',True,'4')]:
                folder=root/name;folder.mkdir()
                (folder/'metadata.json').write_text(json.dumps(dict(schema_version=1,completed=complete,catalog_version='v1',finished_kst=date)))
                for n in ('recommendation','outfit','search','latency','ai_calls'):(folder/(n+'.json')).write_text(json.dumps({'from':name,'value':None}))
            self.assertEqual(report(root,'search')['run_id'],'m6-old')
            self.assertIsNone(report(root,'search')['report']['value'])
    def test_report_path_rejected(self):
        with self.assertRaises(FileNotFoundError):report('.', '../../.env')
    def test_report_missing_is_404_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):report(directory,'search')
    def test_partial_set_not_selected(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'m6-partial';p.mkdir()
            (p/'metadata.json').write_text(json.dumps(dict(schema_version=1,completed=True,catalog_version='v1')))
            (p/'search.json').write_text('{}')
            with self.assertRaises(FileNotFoundError):report(directory,'search')
    def test_click_probability_rank_and_fit(self):
        self.assertEqual(click_weights([{'persona_fit':.8},{'persona_fit':.4},{'persona_fit':0}]),[.8,.2,0])
    def test_operator_api_error_keeps_null(self):
        def broken(request):raise httpx.ConnectError('test')
        client=OperatorClient('http://test',httpx.Client(transport=httpx.MockTransport(broken)))
        result=client.call('/api/admin/stats');client.close()
        self.assertEqual(result['status'],503);self.assertIsNone(result['body']['value'])
    def test_token_only_admin_header(self):
        observed=[]
        def handler(request):observed.append(request);return httpx.Response(200,json={})
        client=OperatorClient('http://test',httpx.Client(transport=httpx.MockTransport(handler)));client.token='test-only'
        client.call('/health');client.call('/api/admin/stats');client.close()
        self.assertNotIn('x-admin-token',observed[0].headers);self.assertEqual(observed[1].headers['x-admin-token'],'test-only')


if __name__=='__main__':unittest.main()
