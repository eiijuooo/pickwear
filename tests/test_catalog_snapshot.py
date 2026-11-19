"""Admin bulk read preserves the ordinary snapshot contract and is read-only."""
import json
import os
import unittest
from threading import Event
from time import perf_counter
from unittest.mock import MagicMock
from uuid import uuid4
import redis
from rec_models.bandit_store import BanditStore


class SnapshotParsingTests(unittest.TestCase):
    def store(self, payload):
        client=MagicMock()
        client.pipeline.return_value.execute.return_value=[json.dumps(payload)]
        return BanditStore(client)

    def test_missing_fields_and_empty_catalog(self):
        for ids,rows in [([],[]),(['001'],[[False,False,False]])]:
            store=self.store({'rows':rows,'total':False})
            try:
                result=store.snapshot_catalog(ids)
                self.assertTrue(result.available)
                self.assertEqual(result.total,0)
                if ids:self.assertEqual(result.items['001'],dict(impressions=0,clicks=0,reward=0.0))
                store.client.pipeline.assert_called_once_with(transaction=False)
            finally:store._executor.shutdown()

    def test_invalid_numeric_value_is_unavailable_not_zero(self):
        store=self.store({'rows':[['',False,False]],'total':False})
        try:self.assertFalse(store.snapshot_catalog(['001']).available)
        finally:store._executor.shutdown()

    def test_connection_failure_is_unavailable(self):
        store=self.store({})
        store.client.pipeline.return_value.execute.side_effect=redis.ConnectionError()
        try:self.assertFalse(store.snapshot_catalog(['001']).available)
        finally:store._executor.shutdown()

    def test_bulk_deadline_has_no_queued_retry(self):
        release=Event();store=self.store({})
        store.client.pipeline.return_value.execute.side_effect=lambda: release.wait(2)
        try:
            start=perf_counter()
            self.assertFalse(store.snapshot_catalog(['001']).available)
            self.assertLess(perf_counter()-start,.5)
            self.assertFalse(store.snapshot_catalog(['001']).available)
            self.assertEqual(store.client.pipeline.return_value.execute.call_count,1)
        finally:release.set();store._executor.shutdown()


@unittest.skipUnless(os.environ.get('SNAPSHOT_TEST_REDIS_URL'),'isolated Redis URL required')
class RealSnapshotTests(unittest.TestCase):
    def test_values_ranking_and_no_writes(self):
        from tests.test_recommend_core import fixture
        from rec_models.recommend_service import RecommendService
        from common.schema import RecommendRequest
        client=redis.Redis.from_url(os.environ['SNAPSHOT_TEST_REDIS_URL'],decode_responses=True)
        store=BanditStore(client,'snapshot-test:'+uuid4().hex+':')
        catalog=fixture();ids=list(catalog.items)
        for n,key in enumerate(ids):
            client.hset(store.key('item:'+key),mapping={'impressions':n+1,'clicks':n,'reward':str(n*.25),'extra':'ignored'})
        client.set(store.key('global:impressions'),123)
        keys=sorted(client.scan_iter(match=store.prefix+'*'))
        before={k:client.dump(k) for k in keys}
        try:
            old=store.snapshot(ids);new=store.snapshot_catalog(ids)
            self.assertTrue(old.available and new.available)
            self.assertEqual((old.items,old.total),(new.items,new.total))
            service=RecommendService(catalog,store)
            request=RecommendRequest(user_id='fixed',top_n=3,record_impressions=False)
            self.assertEqual(service.recommend(request,snapshot_override=old)['recommendations'],
                             service.recommend(request,snapshot_override=new)['recommendations'])
            self.assertEqual(before,{k:client.dump(k) for k in client.scan_iter(match=store.prefix+'*')})
            client.hincrby(store.key('item:'+ids[0]),'impressions',1)
            self.assertEqual(store.snapshot_catalog(ids).items[ids[0]]['impressions'],old.items[ids[0]]['impressions']+1)
        finally:
            store._executor.shutdown()
            # Only keys created by this test, never FLUSHDB or other namespaces.
            client.delete(*keys)
