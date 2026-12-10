"""Local HTTP demo using preserved catalog data and transient test state."""
import copy
import ipaddress
import json
import os
from pathlib import Path
import socket
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / 'output/catalog-label-release-20261203'
PORTS = {'gateway': 8000, 'search': 8002, 'rec': 8003, 'frontend': 5173}
LOOPBACK = '127.0.0.1'
IMAGE_ROOT = ROOT / 'output/member-closet-20261202/images'
_CONNECT = socket.socket.connect
_GUARDED = False


def configure():
    receipt = json.loads((RELEASE / 'publication-receipt.json').read_text())
    manifest = json.loads((RELEASE / 'release-manifest.json').read_text())
    variables = receipt['runtime_variables']
    allowed = ('CATALOG_RUNTIME', 'STYLE_RUNTIME', 'STYLE_ALLOW_REVIEW',
               'STYLE_ALLOW_FIXTURE', 'STYLE_LABEL_VERSION', 'STYLE_LABEL_SHA256',
               'SEARCH_COLOR_RUNTIME', 'SEARCH_COLOR_SHA256',
               'PRODUCT_PRESENTATION_RUNTIME', 'PRODUCT_PRESENTATION_SHA256')
    values = {key: variables[key] for key in allowed}
    assets = RELEASE / 'release-data'
    values.update(DATA_DIR=str(assets / 'catalog'),
                  STYLE_LABEL_PATH=str(assets / 'style-label-release.json'),
                  SEARCH_COLOR_REVIEW_PATH=str(assets / 'search-color-release.json'),
                  PRODUCT_PRESENTATION_PATH=str(assets / 'product-presentation-release.json'),
                  STYLE_LABEL_DELTA_PATH='', STYLE_V2_ENABLED='1',
                  STYLE_RANK_BONUS=str(manifest['bonus']), OUTFIT_SELECTION_POLICY=manifest['outfit_policy'],
                  AI_DISABLED='1', AI_DAILY_LIMIT='0', AI_RUN_GENERATION_LIMIT='0',
                  AI_RUN_EMBEDDING_LIMIT='0', ACCOUNT_AUTH_ENABLED='0',
                  REDIS_URL='redis://127.0.0.1:16379/0',
                  OBJECT_STORE_ENDPOINT='http://127.0.0.1:19000',
                  SEARCH_ENGINE_URL=f'http://{LOOPBACK}:{PORTS["search"]}',
                  REC_MODELS_URL=f'http://{LOOPBACK}:{PORTS["rec"]}',
                  CORS_ORIGINS=f'http://{LOOPBACK}:{PORTS["frontend"]},http://localhost:{PORTS["frontend"]}')
    os.environ.update(values)
    return assets / 'catalog'


def local_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        host = address[0]
        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = host == 'localhost'
        if not local:
            raise PermissionError('local_demo_blocks_external_connections')
    return _CONNECT(sock, address)


def guard_network():
    global _GUARDED
    if not _GUARDED:
        socket.socket.connect = local_connect
        _GUARDED = True


class Memory:
    """Test-only profile/CAS/cache state; no Redis events, metrics or durability."""
    prefix = 'mac-local-test:'

    def __init__(self):
        self.data, self.expiry, self.lock = {}, {}, threading.RLock()

    def key(self, key):
        return key

    def get(self, key):
        with self.lock:
            if self.expiry.get(key, float('inf')) <= time.monotonic():
                self.data.pop(key, None)
                self.expiry.pop(key, None)
            return copy.deepcopy(self.data.get(key))

    def set(self, key, value, ttl):
        with self.lock:
            self.data[key] = copy.deepcopy(value)
            self.expiry[key] = time.monotonic() + ttl

    def increment(self, key):
        with self.lock:
            self.data[key] = self.data.get(key, 0) + 1

    def run(self, operation):
        from common.redis_state import StateUnavailable
        class ReadPipeline:
            def __init__(self):
                self.results = []

            def get(inner, key):
                inner.results.append(self.get(key))

            def __getattr__(self, name):
                raise StateUnavailable('local_memory_no_redis_pipeline')
        pipe = ReadPipeline()
        operation(pipe)
        return pipe.results

    def eval(self, script, keys, args):
        from api_gateway.style_profiles import SAVE_SCRIPT
        from common.redis_state import StateUnavailable
        if script != SAVE_SCRIPT:
            raise StateUnavailable('local_memory_no_events_or_metrics')
        with self.lock:
            version = int(self.data.get(keys[0], 0))
            if self.data.get(keys[1]) == args[1]:
                self.expiry[keys[1]] = time.monotonic() + args[2]
                return [0, version]
            if version != args[0]:
                return [-1, version]
            self.data[keys[1]], self.data[keys[0]] = args[1], version + 1
            self.expiry[keys[1]] = time.monotonic() + args[2]
            return [1, version + 1]


class LocalImages:
    def __init__(self, catalog):
        self.catalog = catalog
        self.store = self

    def call(self, operation, **kwargs):
        from common.object_store import StoreUnavailable
        raise StoreUnavailable('local_image_files_not_minio')

    def upload(self, body):
        from common.object_store import StoreUnavailable
        raise StoreUnavailable('local_demo_upload_unavailable')

    def get(self, item_id, size):
        from common.object_store import StoreUnavailable
        if item_id not in self.catalog.items:
            raise KeyError(item_id)
        path = IMAGE_ROOT / (item_id + '.jpg')
        if path.parent != IMAGE_ROOT or not path.is_file():
            raise StoreUnavailable('local_snapshot_image_absent')
        body = path.read_bytes()
        mime = ('image/png' if body.startswith(b'\x89PNG') else
                'image/webp' if body.startswith(b'RIFF') else 'image/jpeg')
        return body, mime


def application():
    data = configure()
    guard_network()
    from rec_models.catalog import RecCatalog
    catalog = RecCatalog(data, ROOT / 'persona/persona_registry.json')
    role = os.environ['PICKWEAR_LOCAL_ROLE']
    if role == 'search':
        from search_engine.app import create_app
        from search_engine.engine import SearchEngine
        return create_app(SearchEngine(catalog, ai_disabled=True))
    if role == 'rec':
        from rec_models.app import create_app
        from rec_models.recommend_service import RecommendService
        from rec_models.bandit_store import BanditStore
        return create_app(RecommendService(catalog, BanditStore()))
    if role != 'gateway':
        raise ValueError('unknown_local_role')
    from api_gateway.app import create_app
    from api_gateway.service import GatewayService
    registry = json.loads((ROOT / 'persona/persona_registry.json').read_text())
    service = GatewayService(catalog, registry, Memory(), LocalImages(catalog))
    service.features.read = lambda user: {
        'recent_clicks': [], 'session_interest': {}, 'persona_scores': {},
        'feature_version': 0, 'preferences': {}}
    return create_app(service)
