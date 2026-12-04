"""Healthy concurrent requests must not masquerade as a Redis outage."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import perf_counter, sleep
from unittest import TestCase
from unittest.mock import MagicMock
import redis
from rec_models.bandit_store import BanditStore, REDIS_TIMEOUT


class BatchAdmissionTests(TestCase):
    def test_delayed_worker_does_not_start_redis_after_caller_deadline(self):
        store = BanditStore()
        release = Event()
        pipe = MagicMock()
        submit = store._executor.submit
        def delayed_submit(fn):
            return submit(lambda: (release.wait(2), fn())[-1])
        store._executor.submit = delayed_submit
        try:
            with self.assertRaises(redis.ConnectionError):store._execute(pipe)
        finally:
            release.set(); store._executor.shutdown(wait=True)
        pipe.execute.assert_not_called()
        pipe.reset.assert_called_once()

    def test_two_healthy_overlapping_batches_both_finish(self):
        store = BanditStore()
        started, release = Event(), Event()
        first, second = MagicMock(), MagicMock()
        first.execute.side_effect = lambda: (started.set(), release.wait(2), ['first'])[-1]
        second.execute.return_value = ['second']
        try:
            with ThreadPoolExecutor(max_workers=2) as callers:
                a = callers.submit(store._execute, first)
                self.assertTrue(started.wait(1))
                timing = {}
                b = callers.submit(store._execute, second, timing)
                sleep(.02)
                release.set()
                self.assertEqual(a.result(1), ['first'])
                self.assertEqual(b.result(1), ['second'])
                self.assertGreater(timing['io_lock_wait_ms'], 10)
                self.assertEqual(second.execute.call_count, 1)
        finally:
            release.set(); store._executor.shutdown(wait=True)

    def test_waiting_does_not_extend_deadline_or_queue_a_new_batch(self):
        store = BanditStore()
        started, release = Event(), Event()
        first, second = MagicMock(), MagicMock()
        first.execute.side_effect = lambda: (started.set(), release.wait(2), [])[-1]
        try:
            with ThreadPoolExecutor(max_workers=2) as callers:
                a = callers.submit(store._execute, first)
                self.assertTrue(started.wait(1))
                begin = perf_counter()
                with self.assertRaises(redis.ConnectionError):store._execute(second)
                self.assertLess(perf_counter()-begin, REDIS_TIMEOUT+.15)
                with self.assertRaises(redis.ConnectionError):a.result(1)
                self.assertEqual(second.execute.call_count, 0)
                self.assertEqual(first.execute.call_count, 1)
        finally:
            release.set(); store._executor.shutdown(wait=True)
