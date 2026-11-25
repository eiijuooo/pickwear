"""Offline, fixed-candidate outfit experiment and immutable response preview data.

No HTTP/Redis/provider calls. This is NOT a new gateway E2E verification.
"""
import hashlib
import json
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'tmp/v1-choice-review-20261125'
SOURCE = ROOT / 'tmp/v1-price-stability-20261125'
DATA = SOURCE / 'published-data'
VERSION = 'v20261125-0215'
POOL_SIZE = 50
BUDGET = 200000
ANCHOR = '5339819'
SET_COUNT = 3
TASTES = ('value', 'quality')
CASES = [
    {'id': 'walk', 'purpose': '늦가을 주말에 1시간 산책하고 카페에 가기', 'season': 'fall'},
    {'id': 'pants', 'purpose': '사진에서 고른 올리브 바지를 입고 늦가을에 외출하기',
     'season': 'fall', 'anchor_item_id': ANCHOR},
]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, data):
    with (OUT / name).open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)


def denied(*args, **kwargs):
    raise AssertionError('Network is disabled in this experiment')


def plan():
    OUT.mkdir(exist_ok=False)
    write('plan.json', {'catalog': VERSION, 'human_evaluators': 0,
        'purpose': CASES, 'conditions': {'budget': BUDGET, 'target': 'men',
        'fit': 'regular', 'clicks': [], 'bandit': 'empty isolated snapshot'},
        'fixed_candidate_method': 'Default-profile production RecommendService O1 50 candidates. Freeze IDs and scores; rerank the same candidates for each taste, then production outfit functions.',
        'scope': 'Offline production functions, not gateway HTTP; visual observation is not wear intention.',
        'responses': ['그대로 입겠다', '한 상품을 바꾸면 입겠다', '고를 조합이 없다'],
        'photo_criteria': ['우선: 긴 바지', '올리브·카키 계열', '직선에 가까운 여유 있는 통',
            '발목까지의 긴 기장', '허벅지 앞쪽의 큰 덧댄 포켓'],
        'photo_prior_knowledge': 'This original and results were already examined on 11/25. Criteria are fixed before this new comparison, but this is retrospective, not a blind held-out test.',
        'photo_samples': 1, 'new_provider_calls': 0})


def execute():
    assert (OUT / 'plan.json').exists()
    socket.socket.connect = denied
    socket.create_connection = denied
    from rec_models.catalog import RecCatalog
    from rec_models.recommend_service import RecommendService
    from rec_models.bandit_store import Snapshot
    from rec_models.profile import persona_fit
    from common.schema import RecommendRequest, RerankRequest
    from api_gateway.outfit import build_outfit_sets, swap_outfit
    from api_gateway.outfit_pool import eligible
    from api_gateway.outfit_scores import slot
    from search_engine.config import DEFAULT_MODES

    catalog = RecCatalog(DATA, ROOT / 'persona/persona_registry.json')
    assert catalog.version == VERSION
    service = RecommendService(catalog, None)
    common = {'user_id': 'offline-fixed-pool', 'target_audience': 'men',
              'preferred_fit': 'regular', 'record_impressions': False, 'top_n': POOL_SIZE}
    baseline = service.recommend(RecommendRequest(**common), snapshot_override=Snapshot({}))
    candidates = [{'item_id': r['item_id'], 'score': r['score']} for r in baseline['recommendations']]
    frozen = hashlib.sha256(json.dumps(candidates, sort_keys=True).encode()).hexdigest()
    result = {'scope': 'Offline production functions with frozen O1 candidates; no HTTP or live writes',
        'catalog': VERSION, 'manifest_sha256': sha(DATA / 'index' / VERSION / 'manifest.json'),
        'candidate_sha256': frozen, 'candidates': candidates, 'baseline': baseline,
        'modes': DEFAULT_MODES, 'human_evaluators': 0, 'provider_calls': 0, 'cases': {}}
    for case in CASES:
        params = {'user_id': common['user_id'], 'budget': BUDGET, 'set_count': SET_COUNT,
                  'target_audience': 'men', 'include_outer': 'auto',
                  **{k: v for k, v in case.items() if k in ('season', 'anchor_item_id')}}
        # Mirror O1 top-20 cross and stored anchor vectors. Keep matrix identical across tastes.
        keys = [c['item_id'] for c in candidates if eligible(catalog.items[c['item_id']], params, DEFAULT_MODES)][:20]
        keys = [k for k in keys if k in catalog.positions]
        matrix = {a: {b: float(catalog.matrix[catalog.positions[a]] @ catalog.matrix[catalog.positions[b]])
                      for b in keys} for a in keys}
        if params.get('anchor_item_id'):
            values = catalog.matrix @ catalog.matrix[catalog.positions[ANCHOR]]
            matrix[ANCHOR] = dict(zip(catalog.ids, map(float, values)))
        pair = {}
        for taste in TASTES:
            request = RerankRequest(**common, candidates=candidates, persona_scores={taste: 1.0})
            ranked = service.recommend(request, rerank_only=True, snapshot_override=Snapshot({}))
            assert {r['item_id'] for r in ranked['recommendations']} == {r['item_id'] for r in candidates}
            board = build_outfit_sets(catalog.items, ranked['recommendations'], params,
                modes=DEFAULT_MODES, persona_fits=persona_fit(catalog, {taste: 1.0}), similarities=matrix)
            pools = board.pop('_pools')
            pool_ids = {s: sorted(r['item_id'] for r in rows) for s, rows in pools.items()}
            swaps = []
            for rows in board['sets']:
                assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= BUDGET
                if params.get('anchor_item_id'):
                    assert any(r['item_id'] == ANCHOR and r['locked'] for r in rows)
                swap_params = {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top', 'limit': 6}
                swapped = swap_outfit(catalog.items, pools, swap_params, modes=DEFAULT_MODES, similarities=matrix)
                kept = sum(r['price'] for r in rows if slot(r) != 'top')
                assert len({r['item_id'] for r in swapped['alternatives']}) == len(swapped['alternatives'])
                assert all(kept + r['price'] == r['set_total_price'] <= BUDGET for r in swapped['alternatives'])
                swaps.append(swapped)
            pair[taste] = {'ranked': ranked, 'board': board, 'swaps': swaps, 'pool_ids': pool_ids}
        # Supplemented item pools must be matched, not just the O1 inputs.
        pair['matched_pools'] = pair['value']['pool_ids'] == pair['quality']['pool_ids']
        assert pair['matched_pools'], 'Taste changes supplemented candidates: not a matched comparison'
        result['cases'][case['id']] = {'purpose': case['purpose'], 'params': params, **pair}
    write('outfits.json', result)
    print(json.dumps({'cases': len(result['cases']), 'sets': sum(len(c[t]['board']['sets']) for c in result['cases'].values() for t in TASTES),
                      'candidates': len(candidates), 'matched_pools': True, 'provider_calls': 0}))


if __name__ == '__main__':
    {'plan': plan, 'execute': execute}[sys.argv[1]]()
