"""Cookie sessions coexist with nginx viewer Basic authentication."""
import hmac
import os
from urllib.parse import urlsplit
from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from api_gateway.member_store import MemberStore, MemberError, SESSION_SECONDS
from api_gateway import member_client
from common.ai_policy import CURRENT

COOKIE = '__Host-pickwear_session'
MAX_CREDENTIAL_BODY = 2048


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=12, max_length=128)


def configured_store():
    if os.environ.get('ACCOUNT_AUTH_ENABLED') != '1':
        return None
    path = os.environ.get('ACCOUNT_DB_PATH')
    origin = os.environ.get('ACCOUNT_ORIGIN', '')
    if not path or not os.path.isabs(path) or not origin.startswith('https://'):
        raise RuntimeError('account_storage_and_https_origin_required')
    member_client.proxy_secret()
    return MemberStore(path)


def require_store(service):
    store = getattr(service, 'members', None)
    if not store:
        raise MemberError(409, 'account_mode_unavailable')
    return store


def origin_check(request):
    expected = os.environ.get('ACCOUNT_ORIGIN', '').rstrip('/')
    origin = request.headers.get('origin', '').rstrip('/')
    if not expected or origin != expected or urlsplit(origin).scheme != 'https':
        raise MemberError(403, 'account_origin_rejected')
    if request.headers.get('sec-fetch-site') == 'cross-site':
        raise MemberError(403, 'account_origin_rejected')


async def current(service, request, required=False, mutation=False):
    store = require_store(service)
    token = request.cookies.get(COOKIE)
    member = await run_in_threadpool(store.session, token)
    if required and not member:
        raise MemberError(401, 'session_expired')
    if mutation:
        origin_check(request)
        if not member or not hmac.compare_digest(request.headers.get('x-csrf-token', ''), member['csrf']):
            raise MemberError(403, 'account_csrf_rejected')
    return member


async def bind_user(service, request, user, mutation=False):
    """Legacy UUIDs remain separate. Knowledge of a member UUID gives no access."""
    if not getattr(service, 'members', None):
        return user
    has_cookie = COOKIE in request.cookies
    member = await current(service, request, required=has_cookie, mutation=mutation and has_cookie)
    if member:
        if user != member['id']:
            raise MemberError(403, 'account_changed')
        policy=CURRENT.get()
        if policy is not None:policy.member_id=member['id']
        return member['id']
    if user and await run_in_threadpool(service.members.exists, user):
        raise MemberError(401, 'session_expired')
    return user


def register_routes(app, require, respond):
    @app.exception_handler(MemberError)
    async def member_error(request, error):
        return respond(request, {'error': error.code}, error.status)

    @app.get('/api/account/me')
    async def me(request: Request):
        member = await current(require(), request)
        response = respond(request, {'member': member})
        member_client.bootstrap(request, response)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/api/account/{action}')
    async def account(action: str, request: Request):
        service = require()
        store = require_store(service)
        origin_check(request)
        if action == 'logout':
            await current(service, request, required=True, mutation=True)
            await run_in_threadpool(store.logout, request.cookies.get(COOKIE))
            response = respond(request, {'logged_out': True})
            response.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='lax')
        elif action in ('register', 'login'):
            if len(await request.body()) > MAX_CREDENTIAL_BODY:
                raise MemberError(413, 'request_too_large')
            try:
                body = Credentials.model_validate(await request.json())
            except ValueError:
                raise MemberError(422, 'invalid_credentials_format') from None
            peer, browser = member_client.identity(request)
            token, member = await request.state.work.step('account', '회원 인증', 'store',
                lambda:store.authenticate(body.username, body.password, peer, action == 'register', browser))
            if request.cookies.get(COOKIE):
                await run_in_threadpool(store.logout, request.cookies.get(COOKIE))
            response = respond(request, {'member': member})
            response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, path='/', secure=True,
                                httponly=True, samesite='lax')
        else:
            raise MemberError(404, 'route_not_found')
        response.headers['Cache-Control'] = 'no-store'
        return response
