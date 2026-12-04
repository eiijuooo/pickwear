"""Isolated real HTTP applications; no existing Redis/MinIO or AI provider."""
import json
import os
from pathlib import Path
from api_gateway.app import create_app as gateway_app
from api_gateway.service import GatewayService
from api_gateway.transport import InternalClient
from rec_models.app import create_app as rec_app
from rec_models.catalog import RecCatalog
from rec_models.recommend_service import RecommendService
from rec_models.bandit_store import BanditStore
from search_engine.app import create_app as search_app
from search_engine.engine import SearchEngine
from tools.thin_top_policy.harness import Memory
from tools.railway_quality.paths import ROOT, SNAPSHOT
from tools.outfit_completeness.paths import published_environment
from tools.member_closet.media import media_type
from common.object_store import StoreUnavailable


class SnapshotImages:
    """Preserved product image bytes, served through the real gateway route."""
    @property
    def store(self):
        return self

    def call(self, operation):
        raise StoreUnavailable('snapshot_only_no_minio')

    def get(self, item_id, size):
        file = ROOT / 'output/member-closet-20261202/images' / (item_id + '.jpg')
        if not file.exists():
            raise StoreUnavailable('snapshot_image_absent')
        data = file.read_bytes()
        return data, media_type(data)


def application():
    os.environ.update(published_environment())
    os.environ['AI_DISABLED'] = '1'
    os.environ['OUTFIT_SELECTION_POLICY'] = 'complete-first-v1'
    catalog = RecCatalog(SNAPSHOT, ROOT / 'persona/persona_registry.json')
    role = os.environ['MEMBER_TEST_ROLE']
    if role == 'search':
        return search_app(SearchEngine(catalog, ai_disabled=True))
    if role == 'rec':
        return rec_app(RecommendService(catalog, BanditStore()))
    registry = json.loads((ROOT / 'persona/persona_registry.json').read_text(encoding='utf8'))
    svc = GatewayService(catalog, registry, Memory(), SnapshotImages(), InternalClient())
    # This adapter is explicitly transient memory, not production Redis.
    svc.features.read = lambda user: {'recent_clicks': [], 'session_interest': {},
        'persona_scores': {}, 'feature_version': 0, 'preferences': {}}
    return gateway_app(svc)
