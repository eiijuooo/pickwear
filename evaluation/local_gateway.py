"""Isolated evaluation-only app; image I/O explicitly unavailable, never fake success."""
import json
from pathlib import Path
from common.redis_state import RedisState
from common.object_store import StoreUnavailable
from rec_models.catalog import RecCatalog
from api_gateway.service import GatewayService
from api_gateway.app import create_app
from api_gateway.admin_catalog import catalog_summary
from search_engine.config import data_path


class UnavailableImages:
    @property
    def store(self):return self
    def call(self,*args,**kwargs):raise StoreUnavailable('evaluation_images_not_mounted')
    def get(self,*args):raise StoreUnavailable('evaluation_images_not_mounted')
    def upload(self,*args):raise StoreUnavailable('evaluation_images_not_mounted')


root=Path(__file__).resolve().parents[1]
registry_path=root/'persona/persona_registry.json'
catalog=RecCatalog(data_path(),registry_path)
service=GatewayService(catalog,json.loads(registry_path.read_text(encoding='utf-8')),RedisState(),UnavailableImages())
service.admin_catalog=catalog_summary(catalog,data_path())
app=create_app(service)
