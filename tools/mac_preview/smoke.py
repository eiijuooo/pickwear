"""Verify the connected local demo through Vite; never targets production."""
import json
from pathlib import Path
from uuid import uuid4
import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE = 'http://127.0.0.1:5173'
BUDGET = 200000
MAX_PRICE = 60000
LIMIT = 10
REPORT = ROOT / 'tmp/mac-recovery-20261208/local-http-verification.json'


def main():
    records = []
    with httpx.Client(base_url=BASE, trust_env=False, timeout=30) as client:
        def call(method, endpoint, **kwargs):
            response = client.request(method, endpoint, **kwargs)
            assert response.status_code == 200, (endpoint, response.status_code, response.text[:500])
            body = response.json()
            assert all(key in body for key in ('trace', 'request_id', 'catalog_version')), endpoint
            assert body['ai']['provider_calls'] == 0 if 'ai' in body else True, endpoint
            records.append({'endpoint': endpoint, 'status': response.status_code,
                            'request_id': body['request_id'], 'catalog_version': body['catalog_version'],
                            'ai_calls': body.get('ai', {}).get('provider_calls'),
                            'degraded': body.get('degraded', [])})
            return body
        health = call('GET', '/health')
        assert health['dependencies'] == {'search': True, 'rec': True, 'redis': False, 'minio': False}
        assert health['ai_configuration']['ai_disabled'] is True
        styles = call('GET', '/api/styles')
        selected = next(row['key'] for row in styles['styles'] if row['selectable'])
        user = str(uuid4())
        saved = call('POST', '/api/style-profile', json={
            'user_id': user, 'target_audience': 'women', 'style_ids': [selected],
            'expected_feature_version': 0, 'policy_version': styles['policy_version'],
            'label_version': styles['label_version']})
        applied = saved['applied_style']
        guard = {key: applied[key] for key in ('preference_mode', 'policy_version', 'label_version', 'target_audience')}
        guard.update(expected_feature_version=applied['feature_version'],
                     expected_catalog_version=applied['catalog_version'])
        features = call('GET', '/api/features/' + user)
        assert features['features']['preferences']['style_ids'] == [selected]
        search = call('POST', '/api/personalized-search', json={
            'user_id': user, 'query': '검정 바지 6만 원 이하', 'top_k': LIMIT, **guard})
        assert search['results']
        for row in search['results']:
            assert isinstance(row['item_id'], str)
            assert row['price'] <= MAX_PRICE and row['category_l1'] == 'pants'
            assert row['color'] == 'black'
        recommend = call('GET', '/api/recommend', params={'user_id': user, 'top_n': LIMIT, **guard})
        assert recommend['recommendations']
        anchor = search['results'][0]['item_id']
        outfit = call('POST', '/api/budget-set', json={
            'user_id': user, 'budget': BUDGET, 'set_count': 1,
            'include_outer': 'auto', 'anchor_item_id': anchor, **guard})
        assert outfit['sets']
        rows = outfit['sets'][0]
        total = sum(row['price'] for row in rows)
        assert total <= BUDGET and rows[0]['set_total_price'] == total
        assert anchor in {row['item_id'] for row in rows}
        swapped = call('POST', '/api/outfit/swap', json={
            'user_id': user, 'budget': BUDGET, 'outfit_request_id': outfit['request_id'],
            'item_ids': [row['item_id'] for row in rows], 'swap_slot': 'top',
            'exclude_item_ids': [], 'limit': 3, **guard})
        assert swapped['alternatives']
        old = next(row for row in rows if row['slot'] == 'top')
        kept = [row for row in rows if row['slot'] != 'top']
        for alternative in swapped['alternatives']:
            after = sum(row['price'] for row in kept) + alternative['price']
            assert after <= BUDGET and after == alternative['set_total_price']
            assert alternative['delta_price'] == alternative['price'] - old['price']
        image = client.get('/api/images/5110280')
        assert image.status_code == 200 and image.headers['content-type'].startswith('image/')
        result = {'passed': True, 'base_url': BASE, 'records': records, 'new_ai_calls': 0,
                  'search_results': len(search['results']), 'recommendations': len(recommend['recommendations']),
                  'outfit_sets': len(outfit['sets']), 'swap_candidates': len(swapped['alternatives']),
                  'anchor_preserved': True, 'price_invariants': True, 'local_image_status': image.status_code,
                  'limits': ['transient_memory_not_real_redis', 'local_image_subset_not_minio',
                             'no_member_auth_or_persistent_account_storage', 'no_image_embedding_or_upload']}
        REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
