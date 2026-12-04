import json
import unittest
from unittest.mock import patch
from common import request_boundary as boundary


class RequestBoundaryTests(unittest.TestCase):
    def test_matching_ids_and_monotonic_duration_without_payload(self):
        with patch.object(boundary.LOGGER, 'info') as log, patch.object(boundary.time, 'perf_counter', side_effect=[10, 10.125]):
            span=boundary.begin('gateway','/api/recommend','request-001','catalog-001')
            boundary.finish(span)
        rows=[json.loads(call.args[1]) for call in log.call_args_list]
        self.assertEqual([r['phase'] for r in rows],['start','end'])
        self.assertEqual(rows[1]['elapsed_ms'],125)
        self.assertEqual(rows[0]['request_id'],rows[1]['request_id'])
        self.assertEqual(set(rows[0]),{'service','path','request_id','catalog_version','started_at','phase'})
        self.assertIn('not_full_client_http',rows[1]['scope'])

    def test_health_unknown_and_query_paths_not_logged(self):
        with patch.object(boundary.LOGGER,'info') as log:
            for path in ['/health','/api/images/1','/api/recommend?token=secret']:
                boundary.finish(boundary.begin('gateway',path,'id','version'))
        log.assert_not_called()

    def test_id_newline_is_json_escaped_and_bounded(self):
        with patch.object(boundary.LOGGER,'info') as log:
            boundary.begin('rec','/recommend','id\n'+('x'*200),'version')
        raw=log.call_args.args[1]
        self.assertNotIn('\n',raw)
        self.assertEqual(len(json.loads(raw)['request_id']),128)

    def test_gateway_and_rec_boundaries_use_response_request_id_without_startup(self):
        from fastapi.testclient import TestClient
        from api_gateway.app import create_app as gateway_app
        from rec_models.app import create_app as rec_app
        # No lifespan: no catalog, Redis, SDK preparation or external transport.
        for service,app,method,path in [('gateway',gateway_app(),'GET','/api/recommend'),
                                       ('rec',rec_app(),'POST','/recommend')]:
            with patch.object(boundary.LOGGER,'info') as log:
                client=TestClient(app)
                response=client.request(method,path,headers={'X-Request-ID':'internal-linked-id'},
                    **({'json':{}} if method=='POST' else {}))
                client.close()
            rows=[json.loads(call.args[1]) for call in log.call_args_list]
            self.assertEqual([r['phase'] for r in rows],['start','end'])
            self.assertEqual(rows[0]['service'],service)
            self.assertEqual(rows[0]['request_id'],response.json()['request_id'])
            self.assertEqual(rows[1]['request_id'],rows[0]['request_id'])
