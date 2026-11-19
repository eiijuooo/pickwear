"""Offline verification wiring and explicit recovery target; never AI transport."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tools import verify_policy_ai as check
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import capture_v1_recovery
from export_bundle import sources
from finish_v1_recovery import reusable_minio


class PolicyToolsTests(unittest.TestCase):
    def test_only_request_ledger_uses_shared_state(self):
        state = SimpleNamespace(get=lambda key: ('isolated', key))
        shared = SimpleNamespace(get=lambda key: ('shared', key))
        check.connect_request_ledger(state, shared)
        self.assertEqual(state.get('ai:request:abc:calls'), ('shared', 'ai:request:abc:calls'))
        for key in ('features:u', 'cache:onboarding:x', 'bandit:item:x'):
            self.assertEqual(state.get(key), ('isolated', key))

    def test_persistent_guard_blocks_restarted_process(self):
        from common import ai_gateway as ai
        with TemporaryDirectory() as directory:
            state = SimpleNamespace(eval=lambda *a: 1)
            instance = SimpleNamespace(config={'AI_RUN_ID': 'local-use-20261117', 'AI_DISABLED': '0'})
            with patch.object(check, 'OUT', Path(directory)), patch.object(check, 'shared_state', return_value=state), patch.object(ai, 'instance', return_value=instance):
                check.install_guard('search')
                for i in range(check.EMBEDDING_CAP):
                    self.assertEqual(state.eval(ai.RESERVE_LUA, ['request', 'day', 'metrics:ai_calls:A3'], []), 1)
                with self.assertRaises(ai.AIUnavailable):
                    state.eval(ai.RESERVE_LUA, ['request', 'day', 'metrics:ai_calls:A3'], [])
                self.assertEqual(len(list(Path(directory).glob('attempt-embedding-*'))), 2)

    def test_wrong_catalog_refused_before_capture(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'data/index').mkdir(parents=True)
            (root / 'data/index/current').write_text('unexpected')
            with patch.object(capture_v1_recovery, 'ROOT', root):
                with self.assertRaises(ValueError):
                    capture_v1_recovery.capture(root / 'data/recovery/new', 'expected')
            self.assertFalse((root / 'data/recovery/new').exists())

    def test_current_run_documents_are_exported(self):
        root = Path(__file__).resolve().parents[1]
        _, files = sources(root)
        names = {p.relative_to(root).as_posix() for p in files}
        for name in ('docs/V1_LOCAL_DEMO_20261119.md', 'docs/V1_NO_NEWNESS_20261119.md',
                     'docs/V1_LOCAL_FINAL_EVALUATION_20261119.md'):
            self.assertIn(name, names)

    def test_reuse_minio_requires_same_runtime_identity(self):
        prior = {'services': {'minio': {'container_id': 'c', 'image_id': 'i',
                 'started_at': 't', 'recovery_image_id': 'saved'}}}
        container = {'Id': 'c', 'Image': 'i', 'State': {'StartedAt': 't'}}
        self.assertEqual(reusable_minio(prior, container), 'saved')
        for key in ('container_id', 'image_id', 'started_at'):
            changed = {'services': {'minio': {**prior['services']['minio'], key: 'different'}}}
            with self.assertRaises(ValueError):
                reusable_minio(changed, container)
