"""Correlate request boundaries without logging payloads or credentials."""
import json
import logging
import time
from datetime import datetime, timezone

LOGGER = logging.getLogger('uvicorn.error')
MILLISECONDS = 1000
MAX_REQUEST_ID_LENGTH = 128
PATHS = {
    'gateway': frozenset(('/api/recommend', '/api/personalized-search', '/api/budget-set', '/api/outfit/swap')),
    'rec': frozenset(('/recommend', '/rerank-candidates', '/cross-similarity')),
}


def begin(service, path, request_id, catalog_version):
    if path not in PATHS.get(service, ()):
        return None
    row = {'service': service, 'path': path, 'request_id': str(request_id)[:MAX_REQUEST_ID_LENGTH],
           'catalog_version': catalog_version, 'started_at': datetime.now(timezone.utc).isoformat()}
    LOGGER.info('REQUEST_BOUNDARY %s', json.dumps({**row, 'phase': 'start'}, ensure_ascii=False))
    return row, time.perf_counter()


def finish(span):
    if span is None:
        return
    row, started = span
    LOGGER.info('REQUEST_BOUNDARY %s', json.dumps({**row, 'phase': 'end',
        'ended_at': datetime.now(timezone.utc).isoformat(),
        'elapsed_ms': (time.perf_counter() - started) * MILLISECONDS,
        'scope': 'middleware_until_response_headers_not_full_client_http'}, ensure_ascii=False))
