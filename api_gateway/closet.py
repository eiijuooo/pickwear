"""Account-owned durable outfit snapshots; Redis remains a short-lived edit context."""
from typing import Literal
from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field
from common.redis_state import StateUnavailable
from api_gateway.member_store import MemberError, canonical, digest
from api_gateway.member_auth import current, require_store
from api_gateway import outfit_service, outfit_completion, outfit_top_requirement
from api_gateway.outfit import public_item
from api_gateway.outfit_pool import eligible
from api_gateway.outfit_scores import slot, item_score, set_components, RAW_FALLBACK
from api_gateway.outfit_season import guidance

SNAPSHOT_VERSION = 'member-outfit-v1'
ITEM_FIELDS = ('item_id', 'name', 'brand', 'price', 'price_checked_at', 'price_verified_at',
               'product_url', 'seller_url', 'url', 'link', 'gender', 'color', 'fit', 'sleeve', 'thickness',
               'season', 'category_l1', 'category_l2', 'style_evidence', 'purchase_unit', 'presentation')


class SaveOutfit(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    name: str = Field(min_length=1, max_length=80)
    idempotency_key: str = Field(min_length=16, max_length=100)
    outfit_request_id: str = Field(min_length=1, max_length=100)
    item_ids: list[str] = Field(min_length=2, max_length=3)
    top_requirement: Literal['thin_long_sleeve'] | None = None


def validate_items(service, ids, params):
    items = service.catalog.items
    from common.catalog_eligibility import blocked
    if any(blocked(service.catalog, key) for key in ids):
        raise MemberError(409, 'saved_items_removed_from_outfit_catalog')
    if len(set(ids)) != len(ids) or any(key not in items for key in ids):
        raise MemberError(409, 'saved_items_unavailable')
    slots = [slot(items[key]) for key in ids]
    if len(set(slots)) != len(slots) or not {'top', 'bottom'}.issubset(slots):
        raise MemberError(409, 'saved_outfit_incomplete')
    if params.get('anchor_item_id') and params['anchor_item_id'] not in ids:
        raise MemberError(409, 'saved_anchor_missing')
    target = params.get('target_audience')
    if target and target != 'all' and any(items[key].get('gender') not in (target, 'unisex') for key in ids):
        raise MemberError(409, 'saved_target_mismatch')
    if any(not outfit_top_requirement.matches(items[key], params) for key in ids):
        raise MemberError(409, 'saved_top_condition_mismatch')
    if any(outfit_completion.role(items[key])['base_layer_required'] for key in ids):
        raise MemberError(409, 'saved_layer_required')
    if any(items[key].get('purchase_unit', {}).get('outfit_eligible') is False or items[key].get('is_bundle') for key in ids):
        raise MemberError(409, 'saved_purchase_unit_ineligible')
    if any(not eligible(items[key], params, service.modes, float('inf')) or
           outfit_completion.role(items[key])['base_layer_required'] for key in ids):
        raise MemberError(409, 'saved_items_ineligible')
    total = sum(items[key]['price'] for key in ids)
    if total > params['budget']:
        raise MemberError(409, 'saved_budget_exceeded')
    return total


async def cache_context(service, user, request_id, work):
    try:
        value = await work.step('closet_context', '코디 소유 문맥 확인', 'store',
                               lambda:service.state.get(f'cache:outfit_pool:{user}:{request_id}'))
    except StateUnavailable:
        raise MemberError(503, 'outfit_save_context_unavailable') from None
    if not value:
        raise MemberError(409, 'outfit_save_context_expired')
    return value


def context_params(context, user, top):
    return outfit_service.policy_params({
        'user_id': user, 'budget': context['budget'], 'target_audience': context['target_audience'],
        'season': context.get('season'), 'anchor_item_id': context.get('anchor_item_id'),
        'preference_mode': 'style_v2', 'top_requirement': top, 'query': '',
        'include_outer': context.get('include_outer', 'auto'), 'set_count': 1})


async def save_outfit(service, member, body, work):
    store = require_store(service)
    user = member['id']
    payload_hash = digest(canonical(body.model_dump(exclude={'idempotency_key'})))
    retry = await work.step('closet_retry', '중복 저장 확인', 'store',
                            lambda:store.retry(user, body.idempotency_key, payload_hash))
    if retry:
        return {'outfit': retry, 'saved': True, 'replayed': True}
    context = await cache_context(service, user, body.outfit_request_id, work)
    features, _ = await service.features_for(user, work)
    applied = service.styles.context(features['preferences'], features['feature_version'])
    params = context_params(context, user, body.top_requirement)
    if (context['catalog_version'] != service.catalog.version or context.get('style_context') != applied or
        context.get('outfit_policy_revision') != params['_outfit_policy_revision']):
        raise MemberError(409, 'saved_context_changed')
    total = validate_items(service, body.item_ids, params)
    rows = []
    for key in body.item_ids:
        item = service.catalog.items[key]
        rows.append({**{field:item[field] for field in ITEM_FIELDS if field in item},
                     'item_id': key, 'slot': slot(item), 'locked': key == params.get('anchor_item_id'),
                     'options': item.get('options'), 'option_status': 'catalog_only_no_option_selection',
                     'image_url': f'/api/images/{key}?size=thumb',
                     'style_evidence': service.styles.evidence(key, features['preferences'].get('style_ids', []))})
    snapshot = {'schema_version': SNAPSHOT_VERSION, 'items': rows, 'total': total,
                'remaining': params['budget']-total, 'params': {k:v for k,v in params.items() if k != 'user_id'},
                'catalog_version': service.catalog.version, 'applied_style': applied,
                'outfit_policy': params['_outfit_policy'], 'outfit_policy_revision': params['_outfit_policy_revision'],
                'top_requirement_version': outfit_top_requirement.VERSION,
                'source_request_id': body.outfit_request_id}
    record = await work.step('closet_save', '현재 구성 영속 저장', 'store',
                            lambda:store.save(user, body.idempotency_key, payload_hash, body.name.strip(), snapshot))
    return {'outfit': record, 'saved': True, 'replayed': False}


def current_status(service, record):
    changes = []
    for saved in record['snapshot']['items']:
        now = service.catalog.items.get(saved['item_id'])
        from common.catalog_eligibility import blocked
        removal = blocked(service.catalog, saved['item_id'], 'outfit')
        changes.append({'item_id': saved['item_id'], 'catalog_present': bool(now),
                        'eligibility': removal,
                        'current_price': now.get('price') if now else None,
                        'price_changed': bool(now and now.get('price') != saved['price']),
                        'live_seller_stock_checked': False})
    return {**record, 'current': {'catalog_version': service.catalog.version, 'items': changes}}


async def edit_basis(service, member, snapshot, work):
    features, _ = await service.features_for(member['id'], work)
    if not features['preferences']:
        raise MemberError(409, 'style_profile_required')
    applied = service.styles.context(features['preferences'], features['feature_version'])
    params = outfit_service.policy_params({**snapshot['params'], 'user_id': member['id'],
        'target_audience': applied['target_audience'], 'preference_mode': 'style_v2',
        'policy_version': applied['policy_version'], 'label_version': applied['label_version'],
        'expected_feature_version': features['feature_version'], 'expected_catalog_version': service.catalog.version})
    basis = {'restored': {key: params.get(key) for key in
             ('budget', 'season', 'include_outer', 'top_requirement', 'anchor_item_id')},
             'current': applied, 'prices_and_eligibility': 'current_catalog',
             'saved_snapshot_unchanged': True}
    return params, applied, basis


async def edit(service, member, record, work):
    """Rebuild only the short-lived context; retain the saved composition."""
    snapshot = record['snapshot']
    params, applied, basis = await edit_basis(service, member, snapshot, work)
    ids = [row['item_id'] for row in snapshot['items']]
    validate_items(service, ids, params)
    # No query and no AI: existing recommendation candidates/stored vectors only.
    response = await outfit_service.budget_set(service, params, work)
    context = await cache_context(service, member['id'], work.request_id, work)
    scored = {row['item_id']:row for pool in context['pools'].values() for row in pool}
    matrix = await outfit_service.cross(service, ids, work)
    parsed = context['parsed_query']
    score_params = {**params, '_style_bonus': {
        key: service.styles.bonus * service.styles.evidence(key, applied['style_ids'])['support'] for key in ids}}
    rows = [scored.get(key) or {'item_id':key, 'item_score':item_score(service.catalog.items[key],
            RAW_FALLBACK, RAW_FALLBACK, 'supplement', parsed, score_params, service.modes)} for key in ids]
    parts = set_components(rows, service.catalog.items, params['budget'], parsed, service.modes,
                           matrix, outfit_service.harmony_weight())
    visible = [public_item(service.catalog.items[row['item_id']], row, parts,
               row['item_id'] == params.get('anchor_item_id'), params.get('season')) for row in rows]
    for row in visible:
        row['style_evidence'] = service.styles.evidence(row['item_id'], applied['style_ids'])
    response.update(sets=[visible], set_count=1,
                    outfit_context=outfit_completion.context(service.catalog.items, params, [visible]))
    response['season_context'] = guidance(service.catalog.items, context['pools'], params, service.modes,
                                          eligible, service.catalog.items.get(params.get('anchor_item_id')), [visible])
    return {**response, 'editing_saved_id': record['id'], 'edit_params': params,
            'edit_basis': basis,
            'saved_snapshot_unchanged': True, 'prices_revalidated': True,
            'edit_score_basis': {'source': 'current_pool_and_existing_swap_fallback',
                                 'fallback_item_ids': [key for key in ids if key not in scored]}}


def register_routes(app, require, respond):
    @app.get('/api/closet')
    async def listing(request: Request):
        svc = require()
        member = await current(svc, request, required=True)
        records = await request.state.work.step('closet_list', '저장 코디 조회', 'store', lambda:svc.members.list(member['id']))
        return respond(request, {'outfits': [current_status(svc, row) for row in records], 'ai': {'provider_calls': 0}})

    @app.post('/api/closet')
    async def save(request: Request):
        svc = require()
        member = await current(svc, request, required=True, mutation=True)
        try:
            body = SaveOutfit.model_validate(await request.json())
            if not body.name.strip():
                raise ValueError()
        except ValueError:
            raise MemberError(422, 'invalid_save_request') from None
        return respond(request, await save_outfit(svc, member, body, request.state.work))

    @app.api_route('/api/closet/{key}', methods=['GET', 'DELETE'])
    async def detail(key: str, request: Request):
        svc = require()
        member = await current(svc, request, required=True, mutation=request.method == 'DELETE')
        if request.method == 'DELETE':
            await request.state.work.step('closet_delete', '저장 코디 삭제', 'store', lambda:svc.members.delete(member['id'], key))
            return respond(request, {'deleted': True})
        record = await request.state.work.step('closet_detail', '저장 구성 조회', 'store', lambda:svc.members.get(member['id'], key))
        result = current_status(svc, record)
        try:
            params, _, basis = await edit_basis(svc, member, record['snapshot'], request.state.work)
            result['edit_basis'] = basis
            validate_items(svc, [i['item_id'] for i in record['snapshot']['items']], params)
            result['edit_available'] = True
        except MemberError as error:
            result.update(edit_available=False, edit_error=error.code)
        except StateUnavailable:
            result.update(edit_available=False, edit_error='outfit_save_context_unavailable')
        return respond(request, {'outfit': result})

    @app.post('/api/closet/{key}/edit')
    async def editing(key: str, request: Request):
        svc = require()
        member = await current(svc, request, required=True, mutation=True)
        record = await request.state.work.step('closet_detail', '편집할 저장 구성', 'store', lambda:svc.members.get(member['id'], key))
        return respond(request, await edit(svc, member, record, request.state.work))
