"""Explicit, single-use live gateway verification; not an evaluation entry point.

Run only in the dedicated verification container. Existing AI ledger is shared;
all application state uses an isolated namespace. Never invoked by Compose.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get('AI_VERIFY_OUTPUT', '/evidence'))
NAMESPACE = 'v1-policy-ai-20261119:'
QUERY = '검정 셔츠 고요하면서 정돈된 분위기로 입고 싶어요'
DESCRIPTION = '고요하면서 정돈된 인상을 전하고 싶어요'
GENERATION_CAP = 4
EMBEDDING_CAP = 2


def save(name, value):
    with (OUT / (name + '.json')).open('x', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def shared_state():
    from common.redis_state import RedisState
    from rec_models.bandit_store import BanditStore
    bandit = BanditStore.from_env()
    bandit.prefix = os.environ.get('AI_VERIFY_SHARED_PREFIX', '')
    return RedisState(bandit)


def counters():
    from common.ai_gateway import configuration, public_configuration
    state = shared_state()
    config = configuration()
    day = datetime.now(timezone.utc).strftime('%Y%m%d')
    keys = ['metrics:ai_calls:' + p for p in ('A3', 'A4', 'A5')]
    keys += [f"ai:run:{config['AI_RUN_ID']}:{kind}" for kind in ('generation', 'embedding')]
    keys += ['ai:daily:' + day]
    raw = state.run(lambda pipe: pipe.mget([state.key(k) for k in keys]))[0]
    return {'at': datetime.now(timezone.utc).isoformat(), 'config': public_configuration(),
            'values': dict(zip(keys, [int(v) if v is not None else None for v in raw]))}


def install_guard(role):
    from common import ai_gateway as ai
    state = shared_state()
    original_eval = state.eval

    def guarded_eval(script, keys, args):
        if script == ai.RESERVE_LUA:
            kind = 'embedding' if keys[2].endswith(':A3') else 'generation'
            cap = EMBEDDING_CAP if kind == 'embedding' else GENERATION_CAP
            # Exclusive files persist through process/container restarts. They
            # only restrict this verification; never reset/change live ledgers.
            for slot in range(cap):
                try:
                    with (OUT / f'attempt-{kind}-{slot}.json').open('x') as handle:
                        json.dump({'role': role, 'request_key': keys[0], 'at': time.time()}, handle)
                    break
                except FileExistsError:
                    continue
            else:
                raise ai.AIUnavailable('verification_budget_exhausted')
        return original_eval(script, keys, args)

    state.eval = guarded_eval
    instance = ai.instance()
    from common.ai_state import SerializedState
    instance.state = SerializedState(state)
    assert instance.config.get('AI_RUN_ID') == 'local-use-20261117'
    assert instance.config.get('AI_DISABLED') == '0'


def serve(role):
    import uvicorn
    if role in ('gateway', 'search'):
        install_guard(role)
    apps = {'gateway': 'evaluation.local_gateway:app', 'search': 'search_engine.app:app',
            'rec': 'rec_models.app:app'}
    ports = {'gateway': 18100, 'search': 18102, 'rec': 18103}
    target = apps[role]
    if role == 'gateway':
        from evaluation.local_gateway import app, service
        connect_request_ledger(service.state, shared_state())
        target = app
    uvicorn.run(target, host='127.0.0.1', port=ports[role], access_log=False)


def connect_request_ledger(application_state, ledger_state):
    """Only request accounting is shared; user/features/events stay isolated."""
    isolated_get = application_state.get
    application_state.get = lambda key: ledger_state.get(key) if key.startswith('ai:request:') else isolated_get(key)


def preflight():
    from common.ai_gateway import Gateway, configuration
    from common.ai_policy import AIPolicy, request_policy
    from search_engine.query_parser import parse_details
    from search_engine.engine import PROMPT_DIR, MIN_RESIDUAL_WORDS
    from api_gateway.onboarding import analyze
    registry = json.loads((ROOT / 'persona/persona_registry.json').read_text())
    parsed, _ = parse_details(QUERY)
    assert len(parsed['residual'].split()) >= MIN_RESIDUAL_WORDS
    rules = analyze({'description': DESCRIPTION}, registry, details=True, allow_ai=False)
    assert not rules['keyword_hits']
    keys = []

    class Captured(Exception):
        pass

    class Capture:
        def get(self, key):
            keys.append(key)
            raise Captured()

    config = configuration()
    gateway = Gateway(state=Capture(), config={**config, 'LLM_API_KEY': 'offline-fake-key'})
    original_dns = socket.getaddrinfo
    socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(AssertionError('offline DNS forbidden'))
    try:
        with request_policy(AIPolicy('offline', frozenset(('A3', 'A4')), time.time()+5, 2)):
            try:
                gateway.embed_text(QUERY)
            except Captured:
                pass
            prompt = (PROMPT_DIR / 'search_parse.txt').read_text() + '\n' + json.dumps({'residual': parsed['residual']}, ensure_ascii=False)
            try:
                gateway.complete_json(prompt, json.loads((PROMPT_DIR / 'search_parse.schema.json').read_text()))
            except Captured:
                pass
    finally:
        socket.getaddrinfo = original_dns
    cached = [shared_state().get(k) is not None for k in keys]
    assert len(keys) == 2 and cached == [False, False], 'choose uncached input offline, never delete cache'
    save('plan', {'query': QUERY, 'description': DESCRIPTION, 'parsed': parsed,
                  'cache_keys': keys, 'cached': cached, 'rules': rules,
                  'generation_cap': GENERATION_CAP, 'embedding_cap': EMBEDDING_CAP,
                  'namespace': NAMESPACE, 'shared_ledger': config['AI_RUN_ID'],
                  'sdk_attempts': 1, 'no_retry': True, 'before': counters()})


def execute():
    import httpx
    preflight()
    children = []
    try:
        for role in ('rec', 'search', 'gateway'):
            log = (OUT / (role + '.log')).open('x', encoding='utf-8')
            children.append(subprocess.Popen([sys.executable, __file__, 'serve', '--role', role], stdout=log, stderr=log))
        with httpx.Client(timeout=10, trust_env=False) as client:
            for port in (18100, 18102, 18103):
                for _ in range(90):
                    try:
                        health = client.get(f'http://127.0.0.1:{port}/health')
                        if health.status_code == 200:
                            save('health-' + str(port), health.json())
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError('readiness failed; no supplier request sent')

            def call(name, path, payload=None):
                before = counters()
                start = time.perf_counter()
                try:
                    response = client.post('http://127.0.0.1:18100' + path, json=payload) if payload is not None else client.get('http://127.0.0.1:18100' + path)
                    result = {'status': response.status_code, 'body': response.json()}
                except Exception as error:
                    result = {'status': None, 'error_type': type(error).__name__}
                result.update(elapsed_ms=(time.perf_counter()-start)*1000, before=before, after=counters())
                save(name, result)
                return result.get('body', {})

            body = call('search', '/api/search', {'query': QUERY, 'top_k': 5})
            records = body.get('ai', {}).get('records', [])
            if len(records) == 2 and all(r['status'] == 'ok' for r in records):
                call('search-cache', '/api/search', {'query': QUERY, 'top_k': 5})
            payload = {'user_id': 'policy-ai-review', 'description': DESCRIPTION, 'target_audience': 'women', 'fit_pref': 'over'}
            body = call('onboarding', '/api/onboarding', payload)
            if body.get('source') == 'rule+ai':
                call('onboarding-cache', '/api/onboarding', payload)
                call('select', '/api/onboarding/select', {'user_id': payload['user_id'], 'persona_scores': body['persona_scores']})
            rec = call('recommend', '/api/recommend?user_id=policy-ai-review&top_n=3')
            items = rec.get('recommendations', [])
            if items:
                explanation = {'user_id': payload['user_id'], 'item_ids': [items[0]['item_id']], 'result_request_id': rec['request_id']}
                body = call('explain', '/api/explain-results', explanation)
                if body.get('reason_source') == 'ai':
                    call('explain-cache', '/api/explain-results', explanation)
    finally:
        for child in children:
            child.terminate()
        for child in children:
            child.wait(timeout=20)
        save('after', counters())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('execute', 'serve'))
    parser.add_argument('--role', choices=('rec', 'search', 'gateway'))
    args = parser.parse_args()
    if args.action == 'serve':
        serve(args.role)
    else:
        assert os.environ.get('REDIS_KEY_PREFIX') == NAMESPACE
        execute()
