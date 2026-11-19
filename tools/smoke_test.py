"""Published HTTP smoke; no SDK, raw data, counter reset or fake AI success."""
import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 20
TOP = 12
BUDGET = 200000
LIMIT = 6
POINTS = ('A3', 'A4', 'A5')


def now():
    return datetime.now(timezone.utc).isoformat()


def check_meta(body, version=None):
    assert isinstance(body.get('request_id'), str) and body['request_id']
    assert isinstance(body.get('trace'), list)
    assert body.get('catalog_version')
    if version:
        assert body['catalog_version'] == version, 'catalog changed'


def counters(body):
    values = body.get('ai_calls')
    assert isinstance(values, dict), 'provider counters unavailable'
    assert all(type(values.get(p)) is int and values[p] >= 0 for p in POINTS)
    return {p: values[p] for p in POINTS}


def validate_sets(body, budget, anchor=None):
    assert body['sets'], 'no sets'
    for rows in body['sets']:
        assert len(rows) >= 2
        assert len({r['slot'] for r in rows}) == len(rows)
        assert sum(r['price'] for r in rows) <= budget
        assert sum(r['price'] for r in rows) == rows[0]['set_total_price']
        assert all(isinstance(r['item_id'], str) for r in rows)
        assert all(k in rows[0] for k in ('set_score', 'item_mean_score', 'compatibility_score', 'query_match_score', 'budget_fit_score')), 'set score contract missing'
        assert all(not r.get('is_bundle') and r.get('curation_status') in ('approved','flagged') for r in rows), 'excluded product'
        assert all(r.get('image_url') == f"/api/images/{r['item_id']}?size=thumb" for r in rows)
        if anchor:
            assert anchor in {r['item_id'] for r in rows}


class Audit:
    def __init__(self, base, dest):
        self.client = httpx.Client(base_url=base, timeout=TIMEOUT, trust_env=False)
        self.dest = dest
        self.version = None
        self.records = []
        self.token = dotenv_values(ROOT / '.env').get('ADMIN_TOKEN')
        site_password = dotenv_values(ROOT / '.env').get('SITE_PASSWORD')
        if site_password:
            self.client.auth = httpx.BasicAuth('viewer', site_password)
        assert self.token, 'ADMIN_TOKEN missing in root .env'

    def call(self, stage, method, path, body=None, status=200, admin=False):
        entry = dict(stage=stage, path=path, method=method, request_id=uuid4().hex,
                     started_at=now(), status_code=None, error=None)
        start = time.perf_counter()
        try:
            headers = {'X-Request-ID': entry['request_id']}
            if admin:
                headers['X-Admin-Token'] = self.token
            response = self.client.request(method, path, json=body, headers=headers)
            entry['status_code'] = response.status_code
            data = response.json() if 'application/json' in response.headers.get('content-type', '') else None
            entry['response'] = data
            if data is not None:
                check_meta(data, self.version)
                entry['response_request_id'] = data['request_id']
            assert response.status_code == status, f'{stage}: HTTP {response.status_code}'
            return data, response
        except Exception as error:
            entry['error'] = type(error).__name__
            raise
        finally:
            entry.update(ended_at=now(), elapsed_ms=(time.perf_counter()-start)*1000)
            self.records.append(entry)
            with (self.dest/'http.jsonl').open('a', encoding='utf-8') as log:
                log.write(json.dumps(entry, ensure_ascii=False)+'\n')
            print(stage, entry['status_code'], entry['error'] or 'ok', flush=True)

    def flow(self, user):
        def post(stage, path, data):
            return self.call(stage, 'POST', path, {'user_id': user, **data})[0]
        on = post('onboarding', '/api/onboarding', {'fit_pref': 'over', 'color_pref': 'neutral'})
        selected = post('select', '/api/onboarding/select', {'persona_scores': on['persona_scores']})
        assert selected['stored']
        path = f'/api/recommend?user_id={user}&top_n={TOP}'
        before = self.call('recommend_before', 'GET', path)[0]
        assert len(before['recommendations']) == TOP
        clicked = before['recommendations'][0]['item_id']
        ev = dict(event_type='click', item_id=clicked, request_id=before['request_id'], event_id=uuid4().hex)
        assert post('click', '/api/events', ev)['stored']
        assert post('click_duplicate', '/api/events', ev)['duplicate']
        features = self.call('features', 'GET', f'/api/features/{user}')[0]
        assert clicked in features['features']['recent_clicks']
        after = self.call('recommend_after', 'GET', path)[0]
        assert clicked not in {r['item_id'] for r in after['recommendations']}
        assert [r['item_id'] for r in before['recommendations']] != [r['item_id'] for r in after['recommendations']]
        search = post('search', '/api/personalized-search', {'query': '검정 슬랙스 10만원 이하', 'top_k': TOP})
        assert search['similarity_results'] and search['personalized_results']
        assert {r['item_id'] for r in search['personalized_results']} <= {r['item_id'] for r in search['similarity_results']}
        assert all(r['price'] <= 100000 for r in search['personalized_results'])
        outfit = post('outfit_general', '/api/budget-set', {'budget': BUDGET, 'set_count': 3})
        validate_sets(outfit, BUDGET)
        anchor = outfit['sets'][0][0]['item_id']
        post('outfit_pick', '/api/events', dict(event_type='outfit_pick', item_id=anchor,
             request_id=outfit['request_id'], event_id=uuid4().hex))
        params = {'budget': BUDGET, 'set_count': 3, 'anchor_item_id': anchor}
        fixed = post('outfit_fixed', '/api/budget-set', params)
        validate_sets(fixed, BUDGET, anchor)
        short = post('same_user_shortfall', '/api/budget-set', {**params, 'budget': 1})
        assert not short['sets'] and short['budget_shortfall']
        restored = post('same_user_restored', '/api/budget-set', params)
        validate_sets(restored, BUDGET, anchor)
        rows = restored['sets'][0]
        slot = next(r['slot'] for r in rows if r['item_id'] != anchor)
        swap = dict(budget=BUDGET, item_ids=[r['item_id'] for r in rows], swap_slot=slot, limit=LIMIT)
        first = post('swap_after_recovery', '/api/outfit/swap', swap)
        assert first['alternatives'], 'restored pool has no alternatives'
        assert all(r['set_total_price'] <= BUDGET for r in first['alternatives'])
        assert all(r['item_id'] not in swap['item_ids'] for r in first['alternatives'])
        seen = [r['item_id'] for r in first['alternatives']]
        more = post('swap_more', '/api/outfit/swap', {**swap, 'exclude_item_ids': seen})
        assert not set(seen) & {r['item_id'] for r in more['alternatives']}
        item = self.call('item', 'GET', f'/api/items/{anchor}')[0]
        _, image = self.call('image', 'GET', f'/api/images/{anchor}?size=thumb')
        assert image.headers.get('x-catalog-version') == self.version
        assert image.headers.get('x-request-id') and image.headers.get('x-trace')
        assert image.headers.get('content-type', '').startswith('image/')
        error = self.call('json_error', 'GET', '/api/not-an-endpoint', status=404)[0]
        assert error is not None
        return {'user_id': user, 'anchor': anchor, 'click': clicked, 'features': features,
                'fallback_observations': [r['response'].get('degraded') for r in self.records if isinstance(r.get('response'), dict)]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-ai', action='store_true')
    parser.add_argument('--internal-compose', action='store_true', help='Read search health on server Docker network, never expose 8002')
    parser.add_argument('--base-url', default=os.environ.get('BASE_URL', 'http://127.0.0.1:3000'))
    parser.add_argument('--search-url', default=os.environ.get('SEARCH_BASE_URL', 'http://127.0.0.1:8002'))
    args = parser.parse_args()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]
    dest = ROOT/'evaluation/reports'/('m9-smoke-'+run_id)
    dest.mkdir()
    audit = Audit(args.base_url, dest)
    summary = dict(started_at=now(), base_url=args.base_url, search_url=args.search_url,
                   no_ai_flag=args.no_ai, provider_before=None, provider_after=None,
                   provider_delta=None, status='failed', error=None, synthetic=True)
    try:
        health = audit.call('gateway_health', 'GET', '/health')[0]
        audit.version = health['catalog_version']
        if args.internal_compose:
            raw = subprocess.check_output(['docker','compose','exec','-T','search-engine','python','-c',
                "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8002/health',timeout=5).read().decode())"],
                cwd=ROOT, text=True, encoding='utf-8', timeout=TIMEOUT)
            search=json.loads(raw);check_meta(search,audit.version)
            summary['search_internal_health']=search
        else:
            search = audit.call('search_health', 'GET', args.search_url.rstrip('/')+'/health')[0]
        assert all(h.get('ai_configuration', {}).get('ai_disabled') is True for h in (health, search)), 'actual AI OFF required for this zero-call audit'
        summary.update(catalog_version=audit.version, actual_ai_mode='OFF', physical_network_block=False)
        summary['provider_before'] = counters(audit.call('counters_before', 'GET', '/api/admin/stats', admin=True)[0])
        summary['flow'] = audit.flow('m9-smoke-'+run_id)
        summary['status'] = 'passed'
    except Exception as error:
        summary['error'] = type(error).__name__+': '+str(error)
        summary['failed_stage'] = audit.records[-1]['stage'] if audit.records else 'initialization'
    finally:
        try:
            summary['provider_after'] = counters(audit.call('counters_after', 'GET', '/api/admin/stats', admin=True)[0])
            if summary['provider_before'] is not None:
                summary['provider_delta'] = {p:summary['provider_after'][p]-summary['provider_before'][p] for p in POINTS}
                assert all(v == 0 for v in summary['provider_delta'].values()), 'provider calls observed'
            else:
                raise AssertionError('before counter unavailable')
        except Exception as error:
            summary.update(status='failed', counter_error=type(error).__name__+': '+str(error))
        summary.update(ended_at=now(), attempts=len(audit.records), failed_attempts=sum(r['error'] is not None for r in audit.records))
        (dest/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        audit.client.close()
    print(json.dumps({'status':summary['status'], 'evidence':str(dest), 'error':summary['error'], 'provider_delta':summary['provider_delta']},ensure_ascii=False))
    return 0 if summary['status']=='passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
