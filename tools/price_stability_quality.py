"""Finite real HTTP price/condition checks. Judgement criteria are sealed first."""
import base64
import json
from pathlib import Path
import sys
import time
import httpx
import pyarrow.parquet as pq
import redis
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from price_stability_stack import OUT, NEW, OLD, data, ORIGIN, save
from v1_candidate_measure import seed_user

PREFIX = 'stability:'
CASES = [
    {'id': 'boundary-below', 'query': '유니폼브릿지 바지 55299원 이하', 'target_audience': 'men', 'cap': 55299,
     'hard': ['all prices <= 55299', '2383006 excluded', 'men/unisex'], 'soft': ['pants, named brand']},
    {'id': 'boundary-equal', 'query': '유니폼브릿지 바지 55300원 이하', 'target_audience': 'men', 'cap': 55300,
     'hard': ['all prices <= 55300', '2383006 included', 'men/unisex'], 'soft': ['pants, named brand']},
    {'id': 'female', 'query': '여성 바지 6만원 이하', 'target_audience': 'women', 'cap': 60000,
     'hard': ['women/unisex', 'prices <= 60000'], 'soft': ['pants']},
    {'id': 'khaki-fit', 'query': '남성 카키 레귤러 바지 6만원 이하', 'target_audience': 'men', 'cap': 60000,
     'hard': ['men/unisex', 'prices <= 60000'], 'soft': ['pants', 'khaki/olive', 'regular silhouette']},
    {'id': 'weekend', 'query': '카키 바지 주말 산책', 'target_audience': 'men',
     'hard': ['men/unisex'], 'soft': ['pants', 'khaki/olive; weekend suitability not independently proved']},
]


def plan():
    save('quality-plan.json', {'catalog': NEW, 'cases': CASES,
         'photo_criteria': ['pants', 'olive/khaki', 'straight relaxed leg, patch pockets'],
         'scope': 'existing cached input reproduction, finite Codex visual review; no independent user labels',
         'outfit_criteria': ['anchor unchanged', 'prices/total/balance exact', 'budget respected',
                             'separate visual assessment of season and combination']})


def run(label, cached=False):
    folder = OUT / ('quality-' + label); folder.mkdir()
    items = {r['item_id']: r for r in pq.read_table(data('api-gateway') / 'index' / NEW / 'items.parquet').to_pylist()}
    scores = {r['item_id']: r for r in pq.read_table(data('api-gateway') / 'index' / NEW / 'item_persona_scores.parquet').to_pylist()}
    old_scores = {r['item_id']: r for r in pq.read_table(data('api-gateway') / 'index' / OLD / 'item_persona_scores.parquet').to_pylist()}
    state = redis.Redis(host='127.0.0.1', port=16400)
    auth = ('viewer', dotenv_values(OUT / 'runtime.env')['SITE_PASSWORD'])
    client = httpx.Client(base_url=ORIGIN, auth=auth, trust_env=False, timeout=20)
    result = {'plan': json.loads((OUT / 'quality-plan.json').read_text()), 'requests': {}, 'checks': [], 'provider_calls': 0}
    def call(name, path, payload):
        started = time.perf_counter(); response = client.post(path, json=payload); body = response.json()
        result['requests'][name] = {'status': response.status_code, 'input': payload,
              'body': body, 'ms': (time.perf_counter()-started)*1000}
        # Photo bytes are the known file; don't duplicate them in JSON.
        if 'image_base64' in payload: result['requests'][name]['input'] = {**payload, 'image_base64': '[existing original photo]'}
        result['provider_calls'] += body.get('ai', {}).get('provider_calls', 0)
        assert response.status_code == 200, (name, response.status_code, body.get('error'))
        assert body['catalog_version'] == NEW
        return body
    try:
        cases = result['plan']['cases'] if not cached else []
        if cached:
            photo = base64.b64encode((ROOT / 'output/railway-demo-20261204/테스트 바지.png').read_bytes()).decode()
            cases = [dict(id='photo', query='', image_base64=photo, target_audience='men'),
                     dict(id='text-vector', query='카키 바지 주말 산책', target_audience='men'),
                     dict(id='combined', query='카키 바지 주말 산책', image_base64=photo, target_audience='men')]
        for case in cases:
            user = label + '-' + case['id']; seed_user(state, PREFIX, user)
            body = call(case['id'], '/api/personalized-search', {k:v for k,v in case.items() if k in
                        ('query','image_base64','target_audience')} | {'user_id': user, 'top_k': 50 if not cached else 12})
            rows = body['similarity_results']
            valid = all(r['price'] == items[r['item_id']]['price'] for r in rows)
            if case.get('cap'): valid &= all(r['price'] <= case['cap'] for r in rows)
            valid &= all(items[r['item_id']]['gender'] in (case['target_audience'], 'unisex') for r in rows)
            if case['id'].startswith('boundary'):
                valid &= any(r['item_id']=='2383006' for r in rows) == (case['id']=='boundary-equal')
            result['checks'].append({'case': case['id'], 'hard_conditions_pass': valid,
                                     'returned': len(rows), 'mode': body.get('search_mode')})
        tastes = {}
        for persona in ('value', 'quality'):
            user = label + '-taste'; seed_user(state, PREFIX, user, persona)
            body = call(persona, '/api/personalized-search', {'user_id': user, 'top_k': 12, 'target_audience': 'men',
                      **({'query':'', 'image_base64':photo} if cached else {'query':'카키 바지'})})
            tastes[persona] = body
        result['same_candidates'] = [r['item_id'] for r in tastes['value']['similarity_results']] == [r['item_id'] for r in tastes['quality']['similarity_results']]
        result['taste_comparison'] = []
        for a in tastes['value']['personalized_results']:
            b = next(r for r in tastes['quality']['personalized_results'] if r['item_id']==a['item_id'])
            result['taste_comparison'].append({'id':a['item_id'], 'name':a['name'], 'price':a['price'],
              'discount_rate':items[a['item_id']]['discount_rate'], 'value_rank':tastes['value']['personalized_results'].index(a)+1,
              'quality_rank':tastes['quality']['personalized_results'].index(b)+1,
              'api_personal_scores':[a.get('personal_score'),b.get('personal_score')],
              'api_personal_components':[a.get('personal_components'),b.get('personal_components')],
              'api_combined_scores':[a.get('combined_score'),b.get('combined_score')],
              'catalog_fits':[scores[a['item_id']]['value'],scores[a['item_id']]['quality']]})
        result['changed_score_rows'] = [{'id': key, 'old_value': old_scores[key]['value'], 'new_value': scores[key]['value'],
                                       'old_quality': old_scores[key]['quality'], 'new_quality': scores[key]['quality']}
              for key in ('2383006','4396927','5186941','7398400')]
        for kind, extra in [('general', {}), ('anchored', {'anchor_item_id': '2383006'})]:
            user = label+'-'+kind; seed_user(state, PREFIX, user)
            body = call(kind, '/api/budget-set', {'user_id':user,'budget':200000,'set_count':3,'target_audience':'men',**extra})
            for rows in body['sets']:
                assert all(r['price'] == items[r['item_id']]['price'] for r in rows)
                assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= 200000
                if extra: assert any(r['item_id']=='2383006' and r['locked'] for r in rows)
            if body['sets']:
                rows = body['sets'][0]; payload = {'user_id':user,'budget':200000,'item_ids':[r['item_id'] for r in rows],'swap_slot':'top','target_audience':'men'}
                swapped = call(kind+'-swap', '/api/outfit/swap', payload)
                for item in swapped['alternatives']:
                    assert item['price']==items[item['item_id']]['price']
                    assert item['set_total_price']==item['price']+sum(r['price'] for r in rows if r['slot']!='top')
                result['checks'].append({'case':kind+'-swap','price_anchor_total_pass':True,'alternatives':len(swapped['alternatives'])})
        assert result['provider_calls'] == 0 and result['same_candidates']
        assert all(r.get('hard_conditions_pass', True) for r in result['checks'])
    except Exception as error:
        result['error'] = str(error); raise
    finally:
        client.close()
        (folder / 'quality.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(json.dumps({'label':label,'checks':result['checks'],'provider_calls':result['provider_calls']}))


if __name__ == '__main__':
    if sys.argv[1] == 'plan': plan()
    else: run(sys.argv[1], '--cached' in sys.argv)
