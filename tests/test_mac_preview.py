import socket
import unittest
from unittest.mock import patch
from tools.mac_preview import app


class MacPreviewTests(unittest.TestCase):
    def test_memory_does_not_share_mutable_state(self):
        memory = app.Memory()
        value = {'x': [1]}
        memory.set('a', value, 60)
        value['x'].append(2)
        received = memory.get('a')
        received['x'].append(3)
        self.assertEqual(memory.get('a'), {'x': [1]})

    def test_cache_expiry(self):
        memory = app.Memory()
        with patch.object(app.time, 'monotonic', return_value=10):
            memory.set('a', 1, 5)
        with patch.object(app.time, 'monotonic', return_value=16):
            self.assertIsNone(memory.get('a'))

    def test_style_compare_and_swap(self):
        from api_gateway.style_profiles import SAVE_SCRIPT
        state = app.Memory()
        self.assertEqual(state.eval(SAVE_SCRIPT, ['version', 'value'], [0, 'first', 60]), [1, 1])
        self.assertEqual(state.eval(SAVE_SCRIPT, ['version', 'value'], [0, 'second', 60]), [-1, 1])
        self.assertEqual(state.eval(SAVE_SCRIPT, ['version', 'value'], [1, 'first', 60]), [0, 1])

    def test_profile_round_trip_uses_existing_reader(self):
        import json
        from api_gateway.style_profiles import SAVE_SCRIPT, read_profile
        state = app.Memory()
        prefs = {'target_audience': 'women', 'style_ids': []}
        state.eval(SAVE_SCRIPT, ['user:test:style_version', 'user:test:style_preferences'],
                   [0, json.dumps(prefs), 60])
        self.assertEqual(read_profile(state, 'test'), (prefs, 1))

    def test_remote_network_is_blocked_before_connect(self):
        with socket.socket() as sock, patch.object(app, '_CONNECT') as connect:
            for address in [('203.0.113.1', 443), ('example.org', 443)]:
                with self.assertRaises(PermissionError):
                    app.local_connect(sock, address)
            connect.assert_not_called()
            app.local_connect(sock, ('127.0.0.1', 8000))
            connect.assert_called_once()

    def test_does_not_claim_redis_health(self):
        from common.redis_state import StateUnavailable
        with self.assertRaises(StateUnavailable):
            app.Memory().run(lambda pipe: pipe.ping())
