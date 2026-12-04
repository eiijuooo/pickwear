"""Real candidate services; temporary SQLite and Memory Redis, cached AI only."""
import os
from tools.member_mobile import app as previous
from tools.two_persona_demo import cache_adapter
from tools.two_persona_demo.app import Images
from tools.catalog_cleanup import environment
from .paths import OUT, DATA, ROOT


def application():
    environment.OUT = OUT
    settings = environment.candidate_environment()
    settings.pop('ACCOUNT_AUTH_ENABLED')
    os.environ.update(settings)
    cache_adapter.OUT = OUT
    cache = cache_adapter.CachedOnlyAI()
    from common import ai_gateway
    ai_gateway.configuration = lambda: {'AI_DISABLED': '0', 'LLM_API_KEY': None,
        'QUERY_EMBEDDING_MODEL': cache.data['model'],
        'GENERATION_MODEL': cache.data['generation_model']}
    catalog = previous.RecCatalog(DATA, ROOT/'persona/persona_registry.json')
    role = os.environ['MEMBER_TEST_ROLE']
    if role == 'search':
        return previous.search_app(previous.SearchEngine(catalog, ai=cache, ai_disabled=False))
    if role == 'rec':
        return previous.rec_app(previous.RecommendService(catalog, previous.BanditStore()))
    from tools.two_persona_demo import app as images
    images.OUT = OUT
    registry = previous.json.loads((ROOT/'persona/persona_registry.json').read_text(encoding='utf8'))
    service = previous.GatewayService(catalog, registry, previous.Memory(), Images(), previous.InternalClient())
    service.features.read = lambda user: {'recent_clicks': [], 'session_interest': {},
        'persona_scores': {}, 'feature_version': 0, 'preferences': {}}
    return previous.gateway_app(service)
