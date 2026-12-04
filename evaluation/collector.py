"""Bounded HTTP collection and append-only evidence, separate from metrics."""
import hashlib
import json
from pathlib import Path
from time import perf_counter
from datetime import datetime,timezone
from uuid import uuid4
import httpx
import redis

HTTP_TIMEOUT = 15
POINTS = ('A3', 'A4', 'A5')


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)


def digest(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


class Collector:
    def __init__(self, folder, version, gateway, search, rec, redis_url, namespace, admin_token=None):
        self.folder, self.version = Path(folder), version
        self.urls = dict(gateway=gateway, search=search, rec=rec)
        self.client = httpx.Client(timeout=HTTP_TIMEOUT, trust_env=False)
        self.redis = redis.Redis.from_url(redis_url, decode_responses=True,
                                         socket_timeout=2, socket_connect_timeout=2)
        self.namespace, self.requests = namespace, 0
        self.admin_headers={"X-Admin-Token":admin_token} if admin_token else {}
        self.log = (self.folder/'http.jsonl').open('x', encoding='utf-8')
        self.attempt_log = (self.folder/'attempts.jsonl').open('x', encoding='utf-8')

    def call(self, service, path, payload=None, method='POST', phase='quality', allow_failure=False):
        started = perf_counter()
        record=dict(sequence=self.requests,request_id=str(uuid4()),phase=phase,service=service,path=path,
                    input=payload,started_at=datetime.now(timezone.utc).isoformat())
        self.attempt_log.write(json.dumps(record,ensure_ascii=False)+'\n');self.attempt_log.flush()
        self.requests += 1
        record['ledger_start_ms']=(perf_counter()-started)*1000
        started=perf_counter()
        record['dispatch_at']=datetime.now(timezone.utc).isoformat()
        kwargs = {'params': payload} if method == 'GET' else {'json': payload}
        if path.startswith('/api/admin/'):kwargs['headers']=self.admin_headers
        record.update(status=None,status_code=None,body={},response_request_id=None,error_kind=None,error_type=None)
        caught=None
        try:
            response = self.client.request(method, self.urls[service]+path, **kwargs)
            record.update(status=response.status_code,status_code=response.status_code,
                          http_ms=(perf_counter()-started)*1000,server_timing=response.headers.get('server-timing'))
            try:
                body=response.json()
                if not isinstance(body,dict):raise ValueError('object_response_required')
            except ValueError as error:
                record.update(error_kind='response_parse',error_type=type(error).__name__);caught=error
            else:
                record.update(body=body,response_request_id=body.get('request_id'))
                if body.get('catalog_version')!=self.version:
                    record.update(error_kind='catalog_version',error_type='CatalogVersionMismatch')
                    caught=RuntimeError('catalog_version_changed; results must not be mixed')
        except httpx.HTTPError as error:
            record.update(error_kind='timeout' if isinstance(error,httpx.TimeoutException) else 'transport',error_type=type(error).__name__)
            caught=error
        record.update(ended_at=datetime.now(timezone.utc).isoformat(),ms=(perf_counter()-started)*1000)
        self.log.write(json.dumps(record, ensure_ascii=False)+'\n'); self.log.flush()
        if caught and (not allow_failure or record['error_kind']=='catalog_version'):raise caught
        return record

    def check_off(self):
        rows = {s: self.call(s, '/health', method='GET', phase='guard')['body'] for s in self.urls}
        if rows['gateway']['ai_configuration']['ai_disabled'] is not True:
            raise RuntimeError('remote_gateway_ai_not_off')
        if rows['search'].get('ai_disabled') is not True or rows['search']['ai_configuration']['ai_disabled'] is not True:
            raise RuntimeError('remote_search_ai_not_off')
        return rows

    def counters(self):
        try:
            self.redis.ping()
            raw = self.redis.mget([self.namespace+'metrics:ai_calls:'+p for p in POINTS])
            # Successful Redis GET of a missing monotonic counter means no INCR
            # has occurred in this new namespace, not a failed measurement.
            return {'values': {p: int(v) if v is not None else 0 for p, v in zip(POINTS, raw)},
                    'missing_keys': [p for p, v in zip(POINTS, raw) if v is None], 'available': True}
        except redis.RedisError:
            return {'values': None, 'available': False, 'reason': 'redis_query_failed'}

    def bandit_snapshot(self):
        keys = sorted(self.redis.scan_iter(self.namespace+'bandit:*'))
        values = {}
        for key in keys:
            typ = self.redis.type(key)
            values[key] = (self.redis.hgetall(key) if typ == 'hash' else
                           self.redis.lrange(key, 0, -1) if typ == 'list' else self.redis.get(key))
        serialized = json.dumps(values, sort_keys=True).encode()
        return dict(key_count=len(keys), sha256=hashlib.sha256(serialized).hexdigest(), values=values)

    def close(self):
        self.log.close(); self.attempt_log.close(); self.client.close(); self.redis.close()
