"""No provider traffic: immutable attempts and conservative accounting."""
import json
import tempfile
import unittest
from unittest.mock import patch

import httpx
from tools.photo_color_review.common.ai_gateway import Gateway, ExperimentStopped, EMBED_RESERVE, MODELS


class ExperimentBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.config=patch('tools.photo_color_review.common.ai_gateway.configuration',return_value={'LLM_API_KEY':'test-only'})
        self.status=patch('tools.photo_color_review.common.ai_gateway.key_status',return_value='present')
        self.config.start();self.status.start()
        self.gateway=Gateway(self.tmp.name)

    def tearDown(self):
        self.gateway.close();self.status.stop();self.config.stop();self.tmp.cleanup()

    def test_unknown_failure_keeps_reservation_and_is_never_retried(self):
        with patch.object(self.gateway.client,'post',side_effect=httpx.ReadTimeout('test')) as post:
            first=self.gateway.run('image','embed_image',MODELS['embed_image'],{'x':1})
            again=self.gateway.run('image','embed_image',MODELS['embed_image'],{'x':1})
        self.assertEqual(post.call_count,1)
        self.assertEqual(first['status'],'transport_error')
        self.assertEqual(again['new_calls'],0)
        self.assertEqual(self.gateway.stats()['unknown_or_inflight_usd'],EMBED_RESERVE)
        with self.assertRaises(ExperimentStopped):
            self.gateway.run('image','embed_image',MODELS['embed_image'],{'x':2})

    def test_total_attempt_cap_includes_unfinished_requests(self):
        for n in range(6):self.gateway.reserve(str(n),'embed_image',{'x':n})
        with self.assertRaises(ExperimentStopped):self.gateway.reserve('seventh','embed_image',{})
        self.assertEqual(self.gateway.stats()['attempts']['embed_image'],6)

    def test_provider_usage_and_original_response_saved_before_validation(self):
        body={'candidates':[{'content':{'parts':[{'text':'invalid contract'}]}}],
              'usageMetadata':{'promptTokenCount':100,'candidatesTokenCount':20,'thoughtsTokenCount':10}}
        with patch.object(self.gateway.client,'post',return_value=httpx.Response(200,json=body)):
            result=self.gateway.run('observe','generate',MODELS['generate'],{})
        self.assertAlmostEqual(result['known_usd'],.000070)
        receipt=json.loads((self.gateway.out/'observe.json').read_text())
        self.assertEqual(receipt['raw'],body)

    def test_unapproved_model_and_over_budget_refuse_before_network(self):
        with self.assertRaises(ExperimentStopped):self.gateway.run('bad','generate','other',{})
        self.gateway.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?)',('prior','generate','done',.1,.099,'x',None))
        self.gateway.db.commit()
        with self.assertRaises(ExperimentStopped):self.gateway.reserve('next','embed_image',{})
        self.assertEqual(sum(self.gateway.stats()['attempts'].values()),1)


if __name__=='__main__':unittest.main()
