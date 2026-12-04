"""Safety guards must inspect actual remote state and preserve unknowns."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
import httpx
import redis
from evaluation.collector import Collector, write_json


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.c=Collector(Path(self.temp.name),'v1','http://gateway','http://search','http://rec',
                         'redis://127.0.0.1:1/0','test:')
        self.c.client.close()
    def tearDown(self):
        self.c.close();self.temp.cleanup()
    def client(self,body):
        self.c.client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,json=body)))
    def test_version_change_aborts_but_retains_evidence(self):
        self.client({'catalog_version':'v2'})
        with self.assertRaisesRegex(RuntimeError,'catalog_version_changed'):
            self.c.call('search','/search',{'query':'x'})
        self.assertIn('v2',(Path(self.temp.name)/'http.jsonl').read_text())
    def test_remote_gateway_ai_on_is_rejected(self):
        self.c.call=Mock(return_value={'body':{'ai_configuration':{'ai_disabled':False}}})
        with self.assertRaisesRegex(RuntimeError,'remote_gateway_ai_not_off'):self.c.check_off()
    def test_remote_search_ai_on_is_rejected(self):
        self.c.call=Mock(side_effect=[{'body':{'ai_configuration':{'ai_disabled':True}}},
            {'body':{'ai_disabled':False,'ai_configuration':{'ai_disabled':False}}},{'body':{}}])
        with self.assertRaisesRegex(RuntimeError,'remote_search_ai_not_off'):self.c.check_off()
    def test_redis_failure_not_zero(self):
        self.c.redis=Mock();self.c.redis.ping.side_effect=redis.ConnectionError()
        self.assertIsNone(self.c.counters()['values'])
    def test_missing_counter_is_explicit(self):
        self.c.redis=Mock();self.c.redis.mget.return_value=[None,'2',None]
        result=self.c.counters()
        self.assertEqual(result['missing_keys'],['A3','A5'])
        self.assertEqual(result['values'],{'A3':0,'A4':2,'A5':0})
    def test_evidence_never_overwritten(self):
        path=Path(self.temp.name)/'evidence.json';write_json(path,{'old':True})
        with self.assertRaises(FileExistsError):write_json(path,{'new':True})
        self.assertEqual(json.loads(path.read_text()),{'old':True})


if __name__=='__main__':unittest.main()
