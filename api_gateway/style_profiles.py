"""New-mode storage never rewrites legacy ratios/interest/weights."""
import json
from common.redis_state import StateUnavailable
from common.style_policy import MODE, enabled, validate_selection
from common.style_selection import INACTIVE_STYLE_IDS, DESCRIPTIONS, active_ids
from api_gateway.member_store import MemberError

PROFILE_TTL = 30 * 24 * 60 * 60
SAVE_SCRIPT = """
local version=tonumber(redis.call('GET',KEYS[1]) or '0')
local old=redis.call('GET',KEYS[2])
if old==ARGV[2] then redis.call('EXPIRE',KEYS[2],ARGV[3]);return {0,version} end
if version~=tonumber(ARGV[1]) then return {-1,version} end
redis.call('SET',KEYS[2],ARGV[2],'EX',ARGV[3])
version=redis.call('INCR',KEYS[1])
return {1,version}
"""


def read_profile(state, user):
    base = 'user:' + user + ':'
    def read(pipe):
        pipe.get(state.key(base + 'style_preferences'))
        pipe.get(state.key(base + 'style_version'))
    prefs, version = state.run(read)
    return (json.loads(prefs) if prefs else None), int(version or 0)


def require(service):
    from api_gateway.service import GatewayError
    if not enabled() or service.styles is None:
        raise GatewayError(409, 'style_mode_unavailable')
    return service.styles


def guard(service, params, features, swap=False):
    from api_gateway.service import GatewayError
    prefs = features['preferences']
    if prefs.get('preference_mode') != MODE:
        if params.get('preference_mode') == MODE:
            raise GatewayError(409, 'style_profile_required')
        return params
    store = require(service)
    if params.get('preference_mode') != MODE:
        raise GatewayError(409, 'style_client_refresh_required', {'reload_required': True})
    context = store.context(prefs, features['feature_version'])
    if (params.get('expected_feature_version') != context['feature_version']
        or params.get('policy_version') != store.version or params.get('label_version') != store.label_version
        or params.get('expected_catalog_version') != service.catalog.version):
        raise GatewayError(409, 'style_context_changed', {'applied_style': context})
    if params.get('target_audience') not in (None, prefs['target_audience']):
        raise GatewayError(409, 'style_audience_conflict', {'applied_style': context})
    value = {**params, 'target_audience': prefs['target_audience'],
             'style_ids': active_ids(prefs['style_ids']), 'policy_version': store.version,
             'label_version': store.label_version, 'preference_mode': MODE}
    for key in ('preferred_fit', 'persona_hint', 'personalization_weight', 'price_weight',
                'diversity_weight', 'exploration_weight', 'freshness_weight'):
        value.pop(key, None)
    return value


async def select(service, payload, work):
    from api_gateway.service import GatewayError
    store = require(service)
    if payload['policy_version'] != store.version or payload['label_version'] != store.label_version:
        raise GatewayError(409, 'style_context_changed')
    ids = validate_selection(payload['style_ids'])
    prefs = {'preference_mode': MODE, 'target_audience': payload['target_audience'], 'style_ids': ids,
             'policy_version': store.version, 'label_version': store.label_version}
    user = payload['user_id']
    try:
        if getattr(service,'members',None) and await work.step('account_owner','회원 설정 경로','store',lambda:service.members.exists(user)):
            changed,version=await work.step('style_save','영속 스타일 설정 확정','store',
                lambda:service.members.save_profile(user,prefs,payload['expected_feature_version']))
        else:
            changed, version = await work.step('style_save', '스타일 설정 확정', 'store', lambda:service.state.eval(
                SAVE_SCRIPT, [f'user:{user}:style_version', f'user:{user}:style_preferences'],
                [payload['expected_feature_version'], json.dumps(prefs, sort_keys=True), PROFILE_TTL]))
    except (StateUnavailable,MemberError):
        raise GatewayError(503, 'preference_not_saved') from None
    if changed < 0:
        raise GatewayError(409, 'style_context_changed', {'feature_version': version})
    return {'stored': True, 'changed': bool(changed), 'preferences': prefs,
            'applied_style': store.context(prefs, version), 'feature_version': version}


async def registry(service, work):
    store = require(service)
    counts = store.support_counts()
    return {'styles': [{'key': s['key'], 'name': s['name'], 'description': DESCRIPTIONS.get(s['key'],s['description']),
                       'supported_items': counts[s['key']], 'available': counts[s['key']] > 0,
                       'selectable': s['key'] not in INACTIVE_STYLE_IDS}
                       for s in store.definition['styles']],
            **store.context({'style_ids': [], 'target_audience': None}), 'max_styles': 2}
