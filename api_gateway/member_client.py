"""Authenticated private proxy metadata and a signed, anonymous throttle cookie.

This cookie is NOT a login session or an ownership claim. Only the Railway
frontend may attest a network address; arbitrary X-Forwarded-For is ignored.
"""
import hashlib
import hmac
import ipaddress
import os
from pathlib import Path
import re
import secrets
import time
from dotenv import dotenv_values
from api_gateway.member_store import MemberError

COOKIE = '__Host-pickwear_client'
CLIENT_SECONDS = 24 * 60 * 60
NONCE_BYTES = 24
MAX_CLIENT_COOKIE = 160
SECRET_PATTERN = re.compile(r'[a-f0-9]{64}\Z')


def proxy_secret():
    path = Path(os.environ.get('SETTINGS_FILE', str(Path(__file__).resolve().parents[1]/'.env')))
    secret = dotenv_values(path, interpolate=False).get('ACCOUNT_PROXY_SECRET') or ''
    if not SECRET_PATTERN.fullmatch(secret):
        raise RuntimeError('account_proxy_secret_required')
    return secret


def signature(value):
    return hmac.new(bytes.fromhex(proxy_secret()), value.encode(), hashlib.sha256).hexdigest()


def network(request):
    # nginx overwrites both headers, including caller-supplied copies. The
    # public edge's X-Real-IP is metadata from our trusted frontend, not XFF.
    key = request.headers.get('x-account-proxy-key', '')
    if not hmac.compare_digest(key.encode('utf8'), proxy_secret().encode('ascii')):
        raise MemberError(403, 'account_proxy_rejected')
    try:
        address = ipaddress.ip_address(request.headers.get('x-account-client-ip', ''))
    except ValueError:
        raise MemberError(503, 'account_client_unavailable') from None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return signature('network:' + str(address))


def client_id(request, now=None):
    now = time.time() if now is None else now
    value = request.cookies.get(COOKIE, '')
    if len(value) > MAX_CLIENT_COOKIE:
        return None
    try:
        stamp, nonce, signed = value.split('.')
        valid = (bool(SECRET_PATTERN.fullmatch(signed)) and len(nonce) == NONCE_BYTES * 2 and all(c in '0123456789abcdef' for c in nonce)
                 and 0 <= now - int(stamp) < CLIENT_SECONDS
                 and hmac.compare_digest(signed, signature('client:' + stamp + '.' + nonce)))
    except (ValueError, OverflowError):
        valid = False
    return nonce if valid else None


def bootstrap(request, response):
    network(request)
    if client_id(request):
        return
    value = str(int(time.time())) + '.' + secrets.token_hex(NONCE_BYTES)
    response.set_cookie(COOKIE, value + '.' + signature('client:' + value),
                        max_age=CLIENT_SECONDS, path='/', secure=True, httponly=True, samesite='lax')


def identity(request):
    peer = network(request)
    browser = client_id(request)
    if not browser:
        raise MemberError(428, 'account_client_refresh_required')
    return peer, browser
