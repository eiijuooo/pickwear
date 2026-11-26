"""Loopback thumbnail bridge: copy a missing published asset, then use the test gateway.

Only GET of manifest-listed thumbnails is supported. All source access is read-only;
uploads, feature writes and AI never pass this bridge. No wholesale object restore.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
from urllib.parse import urlparse, parse_qs, unquote
from pathlib import Path
import sys
import threading
import httpx
import pyarrow.parquet as pq
from dotenv import dotenv_values
from demo_candidate_stack import ROOT, OUT, VERSION
sys.path.insert(0, str(ROOT))
from common.object_store import ObjectStore, settings

GATEWAY = 'http://127.0.0.1:20000'
PORT = 20081
ASSETS = {r['item_id']: r for r in pq.read_table(OUT / 'state/index' / VERSION / 'assets.snapshot.parquet').to_pylist()}
source_config = settings()
assert urlparse(source_config['OBJECT_STORE_ENDPOINT']).hostname in ('127.0.0.1', 'localhost'), 'Only the existing local store may supply thumbnails'
SOURCE = ObjectStore(source_config)
TARGET = ObjectStore(dotenv_values(OUT / 'store.env'))
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def do_GET(self):
        parsed = urlparse(self.path)
        ident = unquote(parsed.path.removeprefix('/api/images/'))
        if not parsed.path.startswith('/api/images/') or ident not in ASSETS or parse_qs(parsed.query).get('size', ['thumb']) != ['thumb']:
            self.send_error(404); return
        try:
            with httpx.Client(timeout=10, trust_env=False) as client:
                response = client.get(GATEWAY + self.path)
                if response.status_code == 404:
                    with LOCK:
                        key = ASSETS[ident]['thumb_key']
                        if not TARGET.head(key):
                            body = SOURCE.get(key)
                            TARGET.put(key, body, 'image/webp')
                            with (OUT / 'thumbnail-bridge.jsonl').open('a', encoding='utf-8') as log:
                                log.write(json.dumps({'item_id': ident, 'sha256': hashlib.sha256(body).hexdigest(), 'source': 'local existing MinIO read only', 'target': 'isolated MinIO'}) + '\n')
                    response = client.get(GATEWAY + self.path)
                self.send_response(response.status_code)
                self.send_header('Content-Type', response.headers.get('content-type', 'image/webp'))
                self.send_header('Content-Length', str(len(response.content)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers(); self.wfile.write(response.content)
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception:
            self.send_error(502, 'isolated_thumbnail_unavailable')


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
