"""Offline proposals only: budget-feasible top supplementation and season boundaries.

Never imported by an application service. Network is denied; saved O1 inputs and
the published v20261125-0215 catalog are reused. Production SPEC stays unchanged.
"""
import copy
import hashlib
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from choice_review_data import DATA, VERSION, denied, read

OUT = ROOT / 'tmp/v1-quality-options-20261126'
PRIOR = ROOT / 'tmp/v1-choice-followup-20261125'
CONTROLLED = ROOT / 'tmp/v1-choice-review-20261125/outfits.json'
BUDGET = 200000
EXPENSIVE_PANTS = '1734014'
PHOTO_PANTS = '5339819'
SUMMER_SHORTS = '6519198'
SET_COUNT = 3
SWAP_LIMIT = 6
CROSS_LIMIT = 20
BOUNDARY_MARGIN_WON = 1
SEASON = 'fall'
TASTES = ('value', 'quality')


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def signature(board):
    return [[(r['item_id'], r['price'], r['set_total_price'], r['set_score']) for r in rows]
            for rows in board['sets']]


def main():
    socket.socket.connect = denied
    socket.create_connection = denied
    OUT.mkdir(exist_ok=False)
    from rec_models.catalog import RecCatalog
    from rec_models.profile import persona_fit
    import api_gateway.outfit as core
    from api_gateway.outfit_pool import eligible, POOL_FILL
    from api_gateway.outfit_scores import slot, RAW_FALLBACK, season_overlap
    from search_engine.config import DEFAULT_MODES

    controlled, prior = read(CONTROLLED), read(PRIOR / 'analysis.json')
    historical = read(PRIOR / 'historical-season.json')
    catalog = RecCatalog(DATA, ROOT / 'persona/persona_registry.json')
    assert catalog.version == VERSION
    original_make_pools = core.make_pools
    plan = {
        'scope': 'Network-denied pure functions. Proposals are not live API or approved app changes.',
        'catalog': VERSION, 'provider_calls': 0, 'human_evaluators': 0,
        'baseline_sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in (CONTROLLED, PRIOR / 'analysis.json', PRIOR / 'historical-season.json')},
        'budget_top_proposal': 'Keep O1 and original pools; append up to POOL_FILL eligible catalog tops fitting anchor plus minimum prices of remaining template pools. Keep O4/O5/O6 scoring, reservation and cross-set uniqueness.',
        'differences_from_SPEC': ['7.3: supplement also when original pool has at least 3 items; append only budget-feasible tops', 'existing SEASON=filter changes eligibility and removes soft season score'],
        'cases': ['expensive pants / 200000 / two tastes: current vs no outer vs top supplement',
                  'expensive pants / same budget / fall soft vs filter',
                  'summer shorts fixed / fall soft vs filter (anchor conflict)',
                  'photo pants / one won below filter minimum (boundary, not representative usability)',
                  'historical general fall comparison reused, not recalculated'],
        'photo_criteria': ['olive/khaki appearance', 'straight roomy silhouette', 'apparent long leg proportion', 'visible front patch pockets'],
        'photo_scope': 'Original and five results already seen. Retrospective visual review, not new blind human judgment.',
    }
    (OUT / 'plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')

    def run(candidates, params, fits, modes, supplement=False):
        additions = []
        anchor = params.get('anchor_item_id')
        ids = [r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']], params, modes)
               and r['item_id'] in catalog.positions][:CROSS_LIMIT]
        matrix = {a: {b: float(catalog.matrix[catalog.positions[a]] @ catalog.matrix[catalog.positions[b]]) for b in ids} for a in ids}
        if anchor:
            matrix[anchor] = dict(zip(catalog.ids, map(float, catalog.matrix @ catalog.matrix[catalog.positions[anchor]])))

        def budget_tops(rows, items, cfg, parsed, attr_modes, persona_fits=None, anchor_item=None, similarities=None):
            pools = original_make_pools(rows, items, cfg, parsed, attr_modes, persona_fits, anchor_item, similarities)
            if not anchor_item or slot(anchor_item) == 'top':
                return pools
            slots = core.TEMPLATES[core.template_for(cfg, anchor_item)]
            reserve = 0
            for name in slots:
                if name in ('top', slot(anchor_item)):
                    continue
                prices = [items[r['item_id']]['price'] for r in pools[name]]
                if not prices:
                    return pools
                reserve += min(prices)
            cap = cfg['budget'] - anchor_item['price'] - reserve
            seen = {r['item_id'] for pool in pools.values() for r in pool}
            keys = [key for key, item in items.items() if key not in seen and slot(item) == 'top'
                    and eligible(item, cfg, attr_modes, cap)
                    and (attr_modes['SEASON'] != 'filter' or season_overlap(item, anchor_item))]
            keys.sort(key=lambda key: (-(persona_fits or {}).get(key, 0), items[key]['price'], key))
            for key in keys[:POOL_FILL]:
                pools['top'].append({'item_id': key, 'raw': RAW_FALLBACK, 'role': 'supplement'})
                additions.append({'item_id': key, 'price': items[key]['price'], 'cap': cap, 'reserved_outer': reserve})
            return pools

        output = {'params': params, 'modes': modes, 'candidate_sha256': sha(candidates), 'added_tops': additions}
        try:
            with patch.object(core, 'make_pools', budget_tops if supplement else original_make_pools):
                board = core.build_outfit_sets(catalog.items, copy.deepcopy(candidates), params,
                    modes=modes, persona_fits=fits, similarities=matrix)
            pools = board.pop('_pools')
            swaps = []
            for rows in board['sets']:
                assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= params['budget']
                if anchor:
                    assert [r['item_id'] for r in rows if r['locked']] == [anchor]
                swap = core.swap_outfit(catalog.items, pools,
                    {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top', 'limit': SWAP_LIMIT},
                    modes=modes, similarities=matrix) if any(r['slot'] == 'top' for r in rows) else None
                if swap:
                    kept = sum(r['price'] for r in rows if r['slot'] != 'top')
                    assert all(kept + r['price'] == r['set_total_price'] <= params['budget'] for r in swap['alternatives'])
                swaps.append(swap)
            output.update(board=board, swaps=swaps,
                summary={'sets': len(board['sets']),
                         'with_top': sum(any(i['slot'] == 'top' for i in s) for s in board['sets']),
                         'swappable_top_sets': sum(bool(s and s['alternatives']) for s in swaps),
                         'top_alternatives': [len(s['alternatives']) if s else 0 for s in swaps],
                         'all_items_include_fall': [all(SEASON in i.get('season', []) for i in s) for s in board['sets']],
                         'totals': [s[0]['set_total_price'] for s in board['sets']],
                         'fixed_and_sums_valid': True})
        except core.OutfitError as error:
            output.update(error=str(error), summary={'sets': 0, 'with_top': 0, 'swappable_top_sets': 0, 'totals': []})
        return output

    result = {'plan_sha256': sha(plan), 'catalog': VERSION, 'provider_calls': 0,
              'human_evaluators': 0, 'missing_top': {}, 'season_edges': {},
              'reused_general_season': historical['runs']}
    params = {'user_id': 'offline-preview', 'budget': BUDGET, 'set_count': SET_COUNT,
              'target_audience': 'men', 'season': None, 'include_outer': 'auto', 'anchor_item_id': EXPENSIVE_PANTS}
    for taste in TASTES:
        candidates = controlled['cases']['pants'][taste]['ranked']['recommendations']
        fits = persona_fit(catalog, {taste: 1.0})
        current = run(candidates, params, fits, DEFAULT_MODES)
        no_outer = run(candidates, {**params, 'include_outer': 'no'}, fits, DEFAULT_MODES)
        assert signature(current['board']) == signature(prior['missing_top'][taste]['current']['board'])
        assert signature(no_outer['board']) == signature(prior['missing_top'][taste]['existing_no_outer_option']['board'])
        result['missing_top'][taste] = {'current': current, 'existing_no_outer': no_outer,
            'budget_top_proposal': run(candidates, params, fits, DEFAULT_MODES, supplement=True)}
        fall_params = {**params, 'season': SEASON}
        result['season_edges']['expensive_' + taste] = {
            mode: run(candidates, fall_params, fits, {**DEFAULT_MODES, 'SEASON': mode}) for mode in ('soft', 'filter')}
    candidates = controlled['cases']['pants']['value']['ranked']['recommendations']
    fits = persona_fit(catalog, {'value': 1.0})
    fixed_summer = {**params, 'anchor_item_id': SUMMER_SHORTS, 'season': SEASON}
    result['season_edges']['summer_anchor_conflict'] = {
        mode: run(candidates, fixed_summer, fits, {**DEFAULT_MODES, 'SEASON': mode}) for mode in ('soft', 'filter')}
    autumn = {**params, 'anchor_item_id': PHOTO_PANTS, 'season': SEASON}
    minima = {}
    for mode in ('soft', 'filter'):
        modes = {**DEFAULT_MODES, 'SEASON': mode}
        minimum = catalog.items[PHOTO_PANTS]['price']
        for name in ('top', 'outer'):
            minimum += min(i['price'] for i in catalog.items.values() if slot(i) == name
                and eligible(i, autumn, modes, float('inf'))
                and (mode != 'filter' or season_overlap(i, catalog.items[PHOTO_PANTS])))
        minima[mode] = minimum
    boundary = {**autumn, 'budget': minima['filter'] - BOUNDARY_MARGIN_WON}
    result['season_edges']['tight_budget_boundary'] = {
        mode: run(candidates, boundary, fits, {**DEFAULT_MODES, 'SEASON': mode}) for mode in ('soft', 'filter')}
    result['boundary_minimums'] = minima
    result['anchor_attributes'] = {key: {k: catalog.items[key].get(k) for k in ('item_id', 'name', 'price', 'season', 'length', 'sleeve')}
                                   for key in (EXPENSIVE_PANTS, PHOTO_PANTS, SUMMER_SHORTS)}
    assert core.make_pools is original_make_pools
    destination = OUT / 'comparison.json'
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(json.dumps({'path': str(destination), 'missing_top': {t: {k: v['summary'] for k, v in runs.items()} for t, runs in result['missing_top'].items()},
        'season_edges': {k: {mode: {'summary': run['summary'], 'error': run.get('error'), 'shortfall': run.get('board', {}).get('budget_shortfall')} for mode, run in pair.items()} for k, pair in result['season_edges'].items()},
        'boundary_minimums': minima}, ensure_ascii=False))


if __name__ == '__main__':
    main()
