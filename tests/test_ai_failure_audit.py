"""A single failed provider attempt retains useful, redacted server evidence."""
import json
import time
import unittest
from unittest.mock import patch

import httpx2

from common.ai_gateway import Gateway, AIUnavailable
from common.ai_policy import AIPolicy, request_policy
from tests.test_ai_gateway import CONFIG, Ledger


class FailureAuditTests(unittest.TestCase):
    def test_sdk_403_is_redacted_in_audit_without_retry(self):
        secret = 'isolated-not-a-real-provider-key'
        seen = []

        def reject(_transport, request):
            seen.append(request.url.path)
            return httpx2.Response(403, request=request, json={'error': {
                'code': 403, 'status': 'PERMISSION_DENIED',
                'message': 'Denied key ' + secret,
                'details': [{'reason': 'API_KEY_SERVICE_BLOCKED',
                             'metadata': {'credential': secret,
                                          'request': 'DO_NOT_LOG_REQUEST'}}],
            }})

        gateway = Gateway(Ledger(), {**CONFIG, 'LLM_API_KEY': secret})
        policy = AIPolicy('offline-403', frozenset(['A3']), time.time() + 5, 1)
        try:
            with patch('httpx2.HTTPTransport.handle_request', reject), \
                    patch('socket.getaddrinfo', side_effect=AssertionError('network forbidden')), \
                    self.assertLogs('uvicorn.error', level='INFO') as logs, request_policy(policy):
                with self.assertRaises(AIUnavailable):
                    gateway.embed_text('offline test input')
            self.assertEqual(len(seen), 1)
            entries = [json.loads(line.split('AI_AUDIT ', 1)[1]) for line in logs.output
                       if 'AI_AUDIT ' in line]
            row = next(entry for entry in entries if entry['event'] == 'completed')
            self.assertEqual(row['request_id'], 'offline-403')
            self.assertEqual(row['provider_calls'], 1)
            self.assertEqual(row['failure_category'], 'permission')
            self.assertEqual(row['error_phase'], 'provider_http')
            self.assertEqual(row['provider_error']['code'], 403)
            self.assertEqual(row['provider_error']['status'], 'PERMISSION_DENIED')
            self.assertEqual(row['provider_error']['reasons'], ['API_KEY_SERVICE_BLOCKED'])
            output = json.dumps(entries)
            for private in (secret, 'DO_NOT_LOG_REQUEST', 'offline test input', 'x-goog-api-key'):
                self.assertNotIn(private, output)
            self.assertIn('[REDACTED]', row['provider_error']['message'])
        finally:
            gateway.close()


if __name__ == '__main__':
    unittest.main()
