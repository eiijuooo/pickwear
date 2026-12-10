"""Forward only server-authenticated member IDs across the private search hop."""
import hashlib
import hmac
import time
from uuid import UUID

MEMBER_HEADER = 'X-AI-Member'
SIGNATURE_HEADER = 'X-AI-Member-Signature'
MAX_HOP_SECONDS = 30
MIN_SECRET_LENGTH = 32


def signing_key():
    from common.ai_gateway import configuration
    value = configuration().get('AI_MEMBER_HOP_SECRET') or ''
    return value if len(value) >= MIN_SECRET_LENGTH else ''


def signature(member, request_id, deadline, secret):
    body = '\n'.join((member, request_id, deadline)).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def headers(member, request_id, deadline):
    secret = signing_key()
    if member and not secret:
        # A missing rollout prerequisite must not silently attribute a member
        # to the anonymous quota. Keep rule search available, but deny AI.
        return {'X-AI-Allow': '0'}
    if not member:
        return {}
    return {MEMBER_HEADER: member, SIGNATURE_HEADER: signature(member, request_id, deadline, secret)}


def verified(headers):
    member = headers.get(MEMBER_HEADER)
    proof = headers.get(SIGNATURE_HEADER, '')
    request_id = headers.get('X-Request-ID', '')
    deadline = headers.get('X-Deadline-Unix', '')
    secret = signing_key()
    try:
        if not secret or not member or str(UUID(member)) != member:
            return None
        if not 0 < float(deadline) - time.time() <= MAX_HOP_SECONDS:
            return None
    except (ValueError, TypeError):
        return None
    return member if hmac.compare_digest(proof, signature(member, request_id, deadline, secret)) else None
