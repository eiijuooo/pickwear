"""Approved photo-only request budget; the ordinary search contract is unchanged."""
import os

FLAG = 'PHOTO_COLOR_RERANK'
PHOTO_SEARCH_SECONDS = 12.0
PHOTO_SEARCH_MAX_CALLS = 4
PHOTO_GENERATION_SECONDS = 10.0


def enabled():
    return os.environ.get(FLAG, 'off').strip().lower() == 'on'


def applies(payload):
    return enabled() and isinstance(payload, dict) and bool(payload.get('image_base64'))
