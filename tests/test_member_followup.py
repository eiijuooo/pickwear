"""Only new proxy/rate and saved-edit boundaries; SQLite real, Redis test memory."""
import asyncio
import copy
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import sqlite3
from unittest.mock import patch
import httpx
from api_gateway.app import create_app
from api_gateway.member_store import MemberStore, MemberError, digest
from api_gateway import member_client
from tests.member_support import ORIGIN, proxy_headers, account_settings
from starlette.requests import Request
from tools.thin_top_policy.harness import create
from tools.outfit_completeness.paths import published_environment
from tools.member_closet.paths import ROOT, OUT
from tools.member_closet.storage import backup

PASSWORD = 'isolated-test-password-only'
RESULT = {'scope': 'real SQLite + ASGI, simulated trusted proxy; memory outfit context, NOT Railway Redis/ingress',
          'checks': [], 'timings_ms': {}, 'provider_calls': 0}


def check(name, condition):
    RESULT['checks'].append({'name': name, 'passed': bool(condition)})
    assert condition, name


def reproduce_old(path):
    old = subprocess.check_output(['git', 'show', 'a19ac07:api_gateway/member_store.py'], cwd=ROOT).decode()
    namespace = {};exec(compile(old, 'a19ac07/member_store.py', 'exec'), namespace)
    store = namespace['MemberStore'](path)
    for _ in range(8):store.rate([('register:ip:' + digest('nginx-peer'), 8)])
    try:store.authenticate('different_account', PASSWORD, 'nginx-peer', True)
    except namespace['MemberError'] as error:
        check('before_shared_nginx_peer_blocks_other_registration', error.status == 429)
    else:raise AssertionError('old failure not reproduced')


async def boundary(path):
    env = {**published_environment(), **account_settings(path.parent), 'AI_DISABLED': '1', 'OUTFIT_SELECTION_POLICY': 'complete-first-v1',
           'ACCOUNT_AUTH_ENABLED': '1', 'ACCOUNT_DB_PATH': str(path), 'ACCOUNT_ORIGIN': ORIGIN}
    with patch.dict(os.environ, env):
        svc, old, internal = await create();await old.aclose()
        app = create_app(svc)
        def client(ip='192.0.2.10'):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers=proxy_headers(ip))
        async with client() as a, client() as b, client('198.51.100.20') as c:
            for agent in (a, b, c):
                r = await agent.get('/api/account/me')
                check('client_bootstrap_secure_cookie', r.status_code == 200 and 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie'])
            check('separate_browser_identity_same_nat', a.cookies.get(member_client.COOKIE) != b.cookies.get(member_client.COOKIE))
            for agent, name in ((a, 'boundary_a'), (b, 'boundary_b')):
                r = await agent.post('/api/account/register', json={'username': name, 'password': PASSWORD})
                check(name + '_registered', r.status_code == 200)
                agent.headers['X-CSRF-Token'] = r.json()['member']['csrf']
            uid = (await b.get('/api/account/me')).json()['member']['id']
            # Fill just the tested boundary; no repeated expensive password work.
            nonce = a.cookies.get(member_client.COOKIE).split('.')[1]
            for _ in range(40):svc.members.rate([('login:client:' + digest(nonce), 40)])
            for _ in range(7):svc.members.rate([('register:client:' + digest(nonce), 8)])
            for action in ('login', 'register'):
                r = await a.post('/api/account/' + action, json={'username': 'blocked_a', 'password': PASSWORD}, headers={'X-Forwarded-For': '203.0.113.99'})
                check(action + '_client_limit_not_xff_bypass', r.status_code == 429)
            r = await b.post('/api/account/login', json={'username': 'boundary_b', 'password': PASSWORD})
            check('same_nat_other_account_login_unblocked', r.status_code == 200)
            b.headers['X-CSRF-Token'] = r.json()['member']['csrf']
            for agent, name in ((c, 'other_network'),):
                r = await agent.post('/api/account/register', json={'username': name, 'password': PASSWORD})
                check('other_network_register_unblocked', r.status_code == 200)
            async with client() as school:
                await school.get('/api/account/me')
                r = await school.post('/api/account/register', json={'username': 'same_school', 'password': PASSWORD})
                check('same_nat_other_registration_unblocked', r.status_code == 200)
            r = await c.get('/api/account/me', headers={'X-Account-Proxy-Key': 'forged'})
            check('forged_private_attestation_rejected', r.status_code == 403)
            r = await c.get('/api/account/me', headers={'X-Account-Client-IP': '192.0.2.1, 198.51.100.1'})
            check('ambiguous_forwarded_ip_rejected', r.status_code == 503)
            original = c.cookies.get(member_client.COOKIE)
            def identity_cookie(value):
                return Request({'type':'http', 'headers':[(b'cookie', (member_client.COOKIE+'='+value).encode())]})
            check('expired_browser_cookie_rejected', member_client.client_id(identity_cookie(original), now=time.time()+member_client.CLIENT_SECONDS) is None)
            c.cookies.clear();c.cookies.set(member_client.COOKIE, original[:-1] + ('a' if original[-1] != 'a' else 'b'))
            r = await c.post('/api/account/login', json={'username': 'other_network', 'password': PASSWORD})
            check('unsigned_or_tampered_browser_rejected', r.status_code == 428)
            c.cookies.clear();await c.get('/api/account/me')
            select = {'user_id': uid, 'target_audience': 'women', 'style_ids': ['casual'], 'expected_feature_version': 0,
                      'policy_version': svc.styles.version, 'label_version': svc.styles.label_version}
            check('profile_saved', (await b.post('/api/style-profile', json=select)).status_code == 200)
            guard = {'preference_mode': 'style_v2', 'expected_feature_version': 1, 'policy_version': svc.styles.version,
                     'label_version': svc.styles.label_version, 'expected_catalog_version': svc.catalog.version}
            params = {'user_id': uid, **guard, 'target_audience': 'women', 'budget': 150000, 'season': 'winter',
                      'anchor_item_id': '6064496', 'top_requirement': 'thin_long_sleeve', 'include_outer': 'auto'}
            # Two occupied scrypt slots: third fails promptly, normal outfit does
            # not wait for their completion. CPU timing is tested separately below.
            entered = threading.Event();release = threading.Event();count = [0];lock = threading.Lock()
            def held_hash(*args, **kwargs):
                with lock:
                    count[0] += 1
                    if count[0] == 2:entered.set()
                if not release.wait(8):raise AssertionError('hash hold deadline exceeded')
                return bytes(64)
            with patch('api_gateway.member_store.hashlib.scrypt', held_hash):
                jobs = [asyncio.create_task(c.post('/api/account/login', json={'username': name, 'password': PASSWORD})) for name in ('burst1', 'burst2')]
                try:
                    await asyncio.wait_for(asyncio.to_thread(entered.wait), timeout=3)
                    started = time.perf_counter()
                    r = await c.post('/api/account/login', json={'username': 'burst3', 'password': PASSWORD})
                    elapsed = (time.perf_counter() - started) * 1000
                    RESULT['timings_ms']['busy_rejection'] = round(elapsed, 2)
                    check('scrypt_third_failfast', r.status_code == 503 and r.json()['error'] == 'account_busy' and elapsed < 1000)
                    started = time.perf_counter()
                    board = await b.post('/api/budget-set', json=params)
                    RESULT['timings_ms']['outfit_while_hash_slots_busy'] = round((time.perf_counter() - started) * 1000, 2)
                    check('outfit_responds_before_hash_release', board.status_code == 200 and not release.is_set())
                    search = await b.post('/api/personalized-search', json={'user_id': uid, **guard, 'query': '바지', 'target_audience': 'women'})
                    check('search_responds_before_hash_release', search.status_code == 200 and not release.is_set())
                finally:release.set();await asyncio.gather(*jobs)
            board = board.json();ids = [i['item_id'] for i in board['sets'][0]]
            saved = await b.post('/api/closet', json={'name': '경계 검수 저장본', 'idempotency_key': 'boundary-save-20261202',
                'outfit_request_id': board['request_id'], 'item_ids': ids, 'top_requirement': 'thin_long_sleeve'})
            check('saved_actual_board', saved.status_code == 200)
            record = saved.json()['outfit'];snapshot = copy.deepcopy(record['snapshot']);key = record['id']
            async def view():return (await b.get('/api/closet/' + key)).json()['outfit']
            async def editing():return await b.post('/api/closet/' + key + '/edit', json={})
            r = await b.post('/api/style-profile', json={**select, 'style_ids': ['street'], 'expected_feature_version': 1})
            check('new_current_style_saved', r.status_code == 200)
            detail = await view();fresh = await editing()
            check('snapshot_not_changed_by_style_change', detail['snapshot'] == snapshot)
            check('edit_uses_current_style_saved_conditions', fresh.status_code == 200 and fresh.json()['edit_basis']['current']['style_ids'] == ['street'] and fresh.json()['edit_params']['season'] == 'winter' and fresh.json()['edit_params']['top_requirement'] == 'thin_long_sleeve')
            check('edit_same_ids_new_context', [r['item_id'] for r in fresh.json()['sets'][0]] == ids and fresh.json()['request_id'] != board['request_id'])
            await b.post('/api/style-profile', json={**select, 'target_audience': 'men', 'expected_feature_version': 2})
            check('target_change_blocks_edit_only', (await editing()).json()['error'] == 'saved_target_mismatch' and (await view())['snapshot'] == snapshot)
            await b.post('/api/style-profile', json={**select, 'expected_feature_version': 3})
            changed = svc.catalog.items[ids[0]];before = copy.deepcopy(changed)
            mutations = [('price_budget', {'price': params['budget'] + 1}, 'saved_budget_exceeded'),
                         ('purchase_unit', {'purchase_unit': {'outfit_eligible': False}}, 'saved_purchase_unit_ineligible'),
                         ('qualification', {'curation_status': 'rejected'}, 'saved_items_ineligible')]
            for name, patch_item, code in mutations:
                changed.update(patch_item)
                detail = await view();r = await editing()
                check(name + '_specific_edit_rejection_snapshot_kept', detail['snapshot'] == snapshot and detail['edit_available'] is False and detail['edit_error'] == code and r.json()['error'] == code)
                changed.clear();changed.update(copy.deepcopy(before))
            changed['price'] += 100
            r = await editing();detail = await view()
            check('new_price_revalidated_old_price_retained', r.status_code == 200 and r.json()['sets'][0][0]['set_total_price'] == snapshot['total'] + 100 and detail['snapshot'] == snapshot)
            changed.clear();changed.update(before)
            missing = svc.catalog.items.pop(ids[0])
            try:check('missing_catalog_item_preserves_detail', (await view())['snapshot'] == snapshot and (await editing()).json()['error'] == 'saved_items_unavailable')
            finally:svc.catalog.items[ids[0]] = missing
            old_version = svc.catalog.version
            try:
                svc.catalog.version = 'test-catalog-changed'
                r = await editing();detail = await view()
                check('catalog_transition_revalidated_not_rewritten', r.status_code == 200 and r.json()['catalog_version'] == svc.catalog.version and detail['snapshot'] == snapshot)
            finally:svc.catalog.version = old_version
            RESULT['sample'] = {'saved_ids': ids, 'saved_total': snapshot['total'], 'saved_conditions': snapshot['params'],
                               'current_style_after_change': fresh.json()['edit_basis']['current']['style_ids']}
            # Retain account and network backstops even when browser cookies or
            # XFF change. Seed the boundary count, not repeated password calls.
            for _ in range(8):svc.members.rate([('login:user:'+digest('protected_user'), 8)])
            r = await c.post('/api/account/login', json={'username':'protected_user','password':PASSWORD})
            check('account_backstop_across_clients', r.status_code == 429)
            network_key='login:network:'+digest(member_client.signature('network:192.0.2.10'))
            with svc.members.db(True) as db:
                db.execute('INSERT INTO attempts VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET count=excluded.count', (network_key, time.time(), 240))
            r = await b.post('/api/account/login', json={'username':'boundary_b','password':PASSWORD})
            check('network_backstop_retained', r.status_code == 429)
            # Keep a connection open with committed WAL pages. A DB-only copy
            # is not the backup operation; SQLite reads the whole transaction.
            live = sqlite3.connect(path)
            live.execute('PRAGMA wal_autocheckpoint=0')
            live.execute('UPDATE closets SET name=? WHERE id=?', ('백업 검수', key));live.commit()
            try:
                destination = path.parent/'backups'/'consistent.sqlite3'
                evidence = backup(path, destination)
                with closing(sqlite3.connect(destination)) as saved_db:
                    row = saved_db.execute('SELECT name FROM closets WHERE id=?', (key,)).fetchone()
                check('sqlite_backup_includes_committed_wal', evidence['integrity'] == 'ok' and row[0] == '백업 검수')
                check('backup_keeps_source_and_wal', path.exists() and Path(str(path)+'-wal').exists())
            finally:live.close()
        await internal.client.aclose()


if __name__ == '__main__':
    try:
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as tmp:
            reproduce_old(Path(tmp)/'before.sqlite3')
            asyncio.run(boundary(Path(tmp)/'after.sqlite3'))
    finally:
        (OUT/'boundary-check.json').write_text(json.dumps(RESULT, ensure_ascii=False, indent=2), encoding='utf8')
    print({'passed': len(RESULT['checks']), 'timings_ms': RESULT['timings_ms'], 'provider_calls': 0})
