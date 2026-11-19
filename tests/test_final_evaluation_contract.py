import argparse,json,tempfile,unittest
from pathlib import Path
import httpx
from evaluation.run_ab import settings,DEFAULT_A,DEFAULT_B,WEIGHTS
from evaluation.collector import Collector

class FinalEvaluationContractTests(unittest.TestCase):
 def test_four_weights_default_and_explicit_zero(self):
  self.assertEqual(len(WEIGHTS),4)
  self.assertEqual(settings(json.dumps(DEFAULT_A)),DEFAULT_A)
  self.assertEqual(settings(json.dumps(DEFAULT_B))['exploration_weight'],0)
  with self.assertRaises(argparse.ArgumentTypeError):settings(json.dumps({**DEFAULT_A,'freshness_weight':1}))
 def test_admin_token_only_admin_path_and_not_in_ledger(self):
  with tempfile.TemporaryDirectory() as folder:
   c=Collector(Path(folder),'v','http://g','http://s','http://r','redis://127.0.0.1:1','test:',admin_token='test-only-secret')
   observed=[];c.client.close()
   def handle(request):
    observed.append(request.headers.get('X-Admin-Token'))
    return httpx.Response(200,json={'catalog_version':'v','request_id':'response','trace':[]})
   c.client=httpx.Client(transport=httpx.MockTransport(handle))
   c.call('gateway','/api/admin/recommend-preview',{})
   c.call('gateway','/api/recommend',{},'GET');c.close()
   self.assertEqual(observed,['test-only-secret',None])
   self.assertNotIn('test-only-secret',(Path(folder)/'http.jsonl').read_text())
