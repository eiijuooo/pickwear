"""Keep every successful input, including an image when text A3 fails."""
import numpy as np
from common import ai_gateway
from search_engine import parallel_ai
from search_engine.retrieval import normalize_query

FAILURES = (ai_gateway.AIUnavailable, ai_gateway.AIInvalidOutput,
            ValueError, TimeoutError, OSError)
PUBLIC_FAILURES = frozenset(('ai_call_limit', 'ai_limit_configuration_invalid', 'ai_disabled', 'ai_not_configured',
    'redis_limit_unavailable', 'deadline_exhausted', 'provider_busy', 'timeout',
    'permission', 'key_authentication', 'quota', 'output_schema',
    'model_contract_mismatch', 'ai_not_allowed', 'provider_transport_or_server'))


def collect(ai, query, image, policy, disabled, has_index):
    kinds = (['text'] if query.strip() else []) + (['image'] if image is not None else [])
    failed, used, vectors = {}, [], []
    if disabled or not has_index:
        reason = 'ai_disabled' if disabled else 'empty_vector_index'
        return None, reason, used, {k: reason for k in kinds}
    image_future = None
    if len(kinds) == 2 and policy and policy.max_calls >= len(kinds) + 1:
        image_future = parallel_ai.start(policy, lambda: normalize_query(ai.embed_image(image)))
    for kind in kinds:
        try:
            if kind == 'text':
                vector = normalize_query(ai.embed_text(query))
            else:
                vector = (parallel_ai.finish(image_future, policy) if image_future
                          else normalize_query(ai.embed_image(image)))
            if vector is None:
                raise ai_gateway.AIUnavailable('deadline_exhausted')
            vectors.append(vector)
            used.append(kind)
        except FAILURES as error:
            failed[kind] = str(error) if str(error) in PUBLIC_FAILURES else 'embedding_unavailable'
    if not vectors:
        return None, next(iter(failed.values()), 'embedding_unavailable'), used, failed
    try:
        return normalize_query(np.mean(vectors, axis=0)), None, used, failed
    except ValueError:
        return None, 'embedding_unavailable', [], {**failed, 'fusion': 'invalid_combined_vector'}
