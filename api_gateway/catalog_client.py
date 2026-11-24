"""Protect browser tabs loaded before catalog rollover support was deployed."""
from api_gateway.service import GatewayError

CAPABILITY_HEADER = 'x-catalog-guard'
CAPABILITY_VERSION = '1'
REFRESH_MESSAGE = '상품 가격이 갱신되었습니다. 새로고침한 뒤 다시 교체해 주세요.'


def require_swap_guard(headers, manifest):
    # An HTTP compatibility guard, not authorization. Server-side operator clients
    # receive complete API prices and keep their existing request contract.
    browser = bool(headers.get('origin') or headers.get('sec-fetch-mode'))
    if (browser and manifest.get('price_update')
            and headers.get(CAPABILITY_HEADER) != CAPABILITY_VERSION):
        raise GatewayError(409, REFRESH_MESSAGE, {
            'error_code': 'client_catalog_refresh_required', 'reload_required': True})
