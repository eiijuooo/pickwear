"""Actual three-app candidate; HTTP clients, real SQLite, explicit Memory Redis."""
import hashlib
import os
from tools.member_mobile import app as previous
from .cache_adapter import CachedOnlyAI
from .paths import OUT,client


class Images(previous.SnapshotImages):
    def get(self,item_id,size):
        root=OUT/'images';root.mkdir(exist_ok=True);file=root/(item_id+'.img')
        if not file.exists():
            with client() as c:
                r=c.get('/api/images/'+item_id,params={'size':'thumb'})
                if r.status_code!=200:raise previous.StoreUnavailable('image_not_available')
                file.write_bytes(r.content)
        data=file.read_bytes();return data,previous.media_type(data)

    def upload(self,image):
        root=previous.Path(os.environ['ACCOUNT_DB_PATH']).parent/'test-uploads';root.mkdir(exist_ok=True)
        key=hashlib.sha256(image).hexdigest();(root/(key+'.img')).write_bytes(image);return key


def application():
    from tools.catalog_cleanup import environment
    environment.OUT=OUT/'catalog-cleanup'
    settings=environment.candidate_environment();settings.pop('ACCOUNT_AUTH_ENABLED')
    os.environ.update(settings);os.environ['AI_DISABLED']='1'
    os.environ['OUTFIT_SELECTION_POLICY']='complete-first-v1'
    from common import ai_gateway
    cache=CachedOnlyAI()
    ai_gateway.configuration=lambda:{'AI_DISABLED':'0','LLM_API_KEY':None,
      'QUERY_EMBEDDING_MODEL':cache.data['model'],'GENERATION_MODEL':cache.data['generation_model']}
    catalog=previous.RecCatalog(OUT/'catalog-cleanup/isolated-data',previous.ROOT/'persona/persona_registry.json')
    role=os.environ['MEMBER_TEST_ROLE']
    if role=='search':return previous.search_app(previous.SearchEngine(catalog,ai=cache,ai_disabled=False))
    if role=='rec':return previous.rec_app(previous.RecommendService(catalog,previous.BanditStore()))
    registry=previous.json.loads((previous.ROOT/'persona/persona_registry.json').read_text(encoding='utf8'))
    svc=previous.GatewayService(catalog,registry,previous.Memory(),Images(),previous.InternalClient())
    svc.features.read=lambda user:{'recent_clicks':[],'session_interest':{},'persona_scores':{},'feature_version':0,'preferences':{}}
    return previous.gateway_app(svc)
