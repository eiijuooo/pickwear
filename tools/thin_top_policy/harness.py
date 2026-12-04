"""Three real ASGI applications; test memory state, no listener/Redis/provider."""
import copy
import json
import threading
import httpx
from common.redis_state import StateUnavailable
from rec_models.catalog import RecCatalog
from rec_models.recommend_service import RecommendService
from rec_models.bandit_store import BanditStore
from rec_models.app import create_app as rec_app
from search_engine.engine import SearchEngine
from search_engine.app import create_app as search_app
from api_gateway.service import GatewayService
from api_gateway.app import create_app as gateway_app
from api_gateway.transport import InternalClient
from api_gateway.style_profiles import SAVE_SCRIPT
from .paths import ROOT,SNAPSHOT,read


class Memory:
    prefix='isolated-test:'
    def __init__(self):self.data={};self.lock=threading.Lock()
    def key(self,key):return key
    def get(self,key):return copy.deepcopy(self.data.get(key))
    def set(self,key,value,ttl):self.data[key]=copy.deepcopy(value)
    def increment(self,key):self.data[key]=self.data.get(key,0)+1
    def run(self,fn):
        class Pipe:
            def __init__(self,state):self.state=state;self.results=[]
            def get(self,key):self.results.append(self.state.get(key))
            def __getattr__(self,name):raise StateUnavailable('unsupported_test_memory_command')
        p=Pipe(self);fn(p);return p.results
    def eval(self,script,keys,args):
        if script!=SAVE_SCRIPT:raise StateUnavailable('unsupported_test_memory_script')
        with self.lock:
            version=int(self.data.get(keys[0],0))
            if self.data.get(keys[1])==args[1]:return [0,version]
            if version!=args[0]:return [-1,version]
            self.data[keys[1]]=args[1];self.data[keys[0]]=version+1
            return [1,version+1]


async def create():
    cat=RecCatalog(SNAPSHOT,ROOT/'persona/persona_registry.json')
    engine=SearchEngine(cat,ai_disabled=True);rec=RecommendService(cat,BanditStore())
    internal=InternalClient();await internal.client.aclose()
    internal.client=httpx.AsyncClient(mounts={
        'http://search/':httpx.ASGITransport(app=search_app(engine)),
        'http://rec/':httpx.ASGITransport(app=rec_app(rec))},trust_env=False)
    svc=GatewayService(cat,read(ROOT/'persona/persona_registry.json'),Memory(),None,internal)
    svc.search_url='http://search';svc.rec_url='http://rec'
    # Legacy state is irrelevant to style mode; style save/read/guard are real.
    svc.features.read=lambda user:{'recent_clicks':[],'session_interest':{},'persona_scores':{},'feature_version':0,'preferences':{}}
    c=httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway_app(svc)),base_url='http://gateway',timeout=30)
    return svc,c,internal


async def select(svc,c,user,target='women',styles=None,version=0):
    result=await c.post('/api/style-profile',json={'user_id':user,'target_audience':target,
        'style_ids':styles or ['casual'],'expected_feature_version':version,
        'policy_version':svc.styles.version,'label_version':svc.styles.label_version})
    assert result.status_code==200,result.text
    return result.json()
