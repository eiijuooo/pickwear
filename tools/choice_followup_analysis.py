"""Trace the existing outfit function without changing its policy or using network."""
from collections import Counter
import copy
import inspect
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from choice_review_data import DATA, VERSION, denied, read

OUT = ROOT / 'tmp/v1-choice-followup-20261125'
PRIOR = ROOT / 'tmp/v1-choice-review-20261125'
BUDGET = 200000
ANCHOR = '1734014'
SET_COUNT = 3
LIMIT = 6
SEASON = 'fall'


def main():
    socket.socket.connect = denied
    socket.create_connection = denied
    from rec_models.catalog import RecCatalog
    from rec_models.profile import persona_fit
    import api_gateway.outfit as core
    from api_gateway.outfit_pool import eligible
    from api_gateway.outfit_scores import slot
    from search_engine.config import DEFAULT_MODES

    OUT.mkdir(exist_ok=True)
    destination = OUT / 'analysis.json'
    if destination.exists():
        raise SystemExit('Preserve completed analysis; use a new evidence folder')
    catalog = RecCatalog(DATA, ROOT / 'persona/persona_registry.json')
    assert catalog.version == VERSION
    controlled = read(PRIOR / 'outfits.json')
    lines, start = inspect.getsourcelines(core.build_outfit_sets)
    budget_line = start + next(i for i, line in enumerate(lines)
                             if 'if cost+item[\'price\']+reserve>' in line)
    source_path = str(Path(inspect.getsourcefile(core)).resolve())

    def run(candidates, params, fits, modes):
        anchor = params.get('anchor_item_id')
        ids = [r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']], params, modes)
               and r['item_id'] in catalog.positions][:20]
        matrix = {a: {b: float(catalog.matrix[catalog.positions[a]] @ catalog.matrix[catalog.positions[b]])
                      for b in ids} for a in ids}
        if anchor:
            matrix[anchor] = dict(zip(catalog.ids, map(float, catalog.matrix @ catalog.matrix[catalog.positions[anchor]])))
        stages, attempts = {}, []
        original = core.make_pools

        def capture(rows, *args, **kwargs):
            stages['O2'] = copy.deepcopy(rows)
            pools = original(rows, *args, **kwargs)
            stages['O3'] = copy.deepcopy(pools)
            return pools

        def tracer(frame, event, arg):
            if event == 'line' and frame.f_code.co_filename == source_path and frame.f_lineno == budget_line:
                v = frame.f_locals
                attempts.append({'assembly_index': v['_'], 'slot': v['name'], 'item_id': v['key'],
                    'price': v['item']['price'], 'cost_before': v['cost'], 'reserved_later': v['reserve'],
                    'fits_reserved_budget': v['cost'] + v['item']['price'] + v['reserve'] <= params['budget']})
            return tracer

        old_trace = sys.gettrace()
        try:
            sys.settrace(tracer)
            with patch.object(core, 'make_pools', capture):
                board = core.build_outfit_sets(catalog.items, candidates, params, modes=modes,
                                              persona_fits=fits, similarities=matrix)
        finally:
            sys.settrace(old_trace)
        pools = board.pop('_pools')
        swaps = []
        for rows in board['sets']:
            assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= params['budget']
            if anchor:
                assert [r['item_id'] for r in rows if r['locked']] == [anchor]
            if any(r['slot'] == 'top' for r in rows):
                swaps.append(core.swap_outfit(catalog.items, pools,
                    {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top', 'limit': LIMIT},
                    modes=modes, similarities=matrix))
            else:
                swaps.append(None)
        return {'params': params, 'modes': modes, 'board': board, 'swaps': swaps,
                'O2': stages.get('O2'), 'O3': stages.get('O3'), 'O4': pools,
                'O5_budget_attempts': attempts,
                'summary': {'sets': len(board['sets']), 'sets_with_top': sum(any(r['slot'] == 'top' for r in rows) for rows in board['sets']),
                    'swappable_top_sets': sum(bool(s and s['alternatives']) for s in swaps),
                    'totals': [rows[0]['set_total_price'] for rows in board['sets']]}}

    result = {'scope': 'Offline existing production functions; not live HTTP or a policy deployment',
              'catalog': VERSION, 'provider_calls': 0, 'human_evaluators': 0, 'missing_top': {}, 'season_comparison': {}}
    params = {'user_id': 'offline-preview', 'budget': BUDGET, 'set_count': SET_COUNT,
              'target_audience': 'men', 'season': None, 'include_outer': 'auto', 'anchor_item_id': ANCHOR}
    for taste in ('value', 'quality'):
        candidates = controlled['cases']['pants'][taste]['ranked']['recommendations']
        fits = persona_fit(catalog, {taste: 1.0})
        current = run(candidates, params, fits, DEFAULT_MODES)
        expected = read(PRIOR / 'preview-boards.json')[taste][ANCHOR]['board']['sets']
        assert [[r['item_id'] for r in rows] for rows in current['board']['sets']] == [[r['item_id'] for r in rows] for rows in expected]
        cap = BUDGET - catalog.items[ANCHOR]['price']
        affordable = sorted((i for i in catalog.items.values() if slot(i) == 'top' and eligible(i, params, DEFAULT_MODES, cap)), key=lambda i:(i['price'],i['item_id']))
        current['affordable_catalog_tops'] = [{'item_id': i['item_id'], 'price': i['price'], 'name': i['name']} for i in affordable]
        current['anchor_remaining'] = cap
        current['O1_top_ids'] = [r['item_id'] for r in candidates if slot(catalog.items[r['item_id']]) == 'top']
        # Existing include_outer=no option is a controlled alternative, not a new rule.
        no_outer = run(candidates, {**params, 'include_outer': 'no'}, fits, DEFAULT_MODES)
        result['missing_top'][taste] = {'current': current, 'existing_no_outer_option': no_outer}

    # Recover the historical O1 candidates from the original HTTP evidence/fixtures when available.
    # The new matched season pair is explicitly separate if the old O1 was not retained.
    candidates = controlled['candidates']
    fits = persona_fit(catalog, controlled['baseline']['persona_scores'])
    general = {k:v for k,v in params.items() if k != 'anchor_item_id'}
    result['season_comparison']['candidate_source'] = 'Existing controlled default O1 50; not the unrecorded historical HTTP O1'
    result['season_comparison']['candidate_sha256'] = controlled['candidate_sha256']
    for label, season, mode in [('unspecified', None, 'soft'), ('fall_soft', SEASON, 'soft'), ('fall_filter_proposal', SEASON, 'filter')]:
        result['season_comparison'][label] = run(candidates, {**general, 'season': season}, fits, {**DEFAULT_MODES, 'SEASON': mode})
    historical = ['4940628', '6519198', '4693802']
    result['historical_items'] = [{k: catalog.items[key].get(k) for k in ('item_id','name','price','season','category_l1','category_l2')} for key in historical]
    result['historical_pair_scope'] = 'Historical HTTP O1 not assumed equal. Matched new pair and original item eligibility recorded separately.'
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'out':str(destination),'missing_top':{t:{k:v['summary'] for k,v in pair.items()} for t,pair in result['missing_top'].items()},
        'season':{k:v['summary'] for k,v in result['season_comparison'].items() if isinstance(v,dict)},'provider_calls':0},ensure_ascii=False))


if __name__ == '__main__':
    main()
