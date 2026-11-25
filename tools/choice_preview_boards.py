"""Finite offline outfit/swap snapshots for every displayed anchor; no API or AI."""
import socket
from choice_review_data import ROOT, OUT, SOURCE, DATA, VERSION, BUDGET, read, write, denied


def main():
    socket.socket.connect = denied
    socket.create_connection = denied
    from rec_models.catalog import RecCatalog
    from rec_models.profile import persona_fit
    from api_gateway.outfit import build_outfit_sets, swap_outfit
    from api_gateway.outfit_pool import eligible
    from search_engine.config import DEFAULT_MODES
    catalog = RecCatalog(DATA, ROOT / 'persona/persona_registry.json')
    controlled = read(OUT / 'outfits.json')
    photo = read(SOURCE / 'quality-cached/quality.json')['requests']['photo']['body']
    keyword = read(SOURCE / 'quality-rules/quality.json')['requests']['value']['body']
    anchors = sorted({r['item_id'] for body in (photo, keyword) for r in body['similarity_results'][:12]})
    output = {}
    for taste in ('value', 'quality'):
        candidates = controlled['cases']['pants'][taste]['ranked']['recommendations']
        fits = persona_fit(catalog, {taste: 1.0})
        output[taste] = {}
        for anchor in anchors:
            params = {'user_id': 'offline-preview', 'budget': BUDGET, 'set_count': 3,
                'target_audience': 'men', 'season': None, 'include_outer': 'auto', 'anchor_item_id': anchor}
            ids = [r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']], params, DEFAULT_MODES)
                   and r['item_id'] in catalog.positions][:20]
            matrix = {a: {b: float(catalog.matrix[catalog.positions[a]] @ catalog.matrix[catalog.positions[b]]) for b in ids} for a in ids}
            if anchor in catalog.positions:
                matrix[anchor] = dict(zip(catalog.ids, map(float, catalog.matrix @ catalog.matrix[catalog.positions[anchor]])))
            board = build_outfit_sets(catalog.items, candidates, params, modes=DEFAULT_MODES,
                persona_fits=fits, similarities=matrix)
            pools = board.pop('_pools')
            meta = {'request_id': f'offline-preview-{taste}-{anchor}', 'catalog_version': VERSION,
                    'ai': {'provider_calls': 0}, 'persona_source': 'preview_browser'}
            board.update(meta)
            swaps = []
            for i, rows in enumerate(board['sets']):
                if not any(r['slot'] == 'top' for r in rows):
                    # SPEC permits two-item partial sets. Do not invent a top or a successful swap.
                    swaps.append(None)
                    continue
                payload = {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top', 'limit': 6}
                swapped = swap_outfit(catalog.items, pools, payload, modes=DEFAULT_MODES, similarities=matrix)
                swapped.update({**meta, 'request_id': meta['request_id'] + f'-swap-{i}', 'trace': []})
                assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= BUDGET
                kept = sum(r['price'] for r in rows if r['slot'] != 'top')
                assert all(kept + r['price'] == r['set_total_price'] <= BUDGET for r in swapped['alternatives'])
                swaps.append(swapped)
            output[taste][anchor] = {'board': board, 'swaps': swaps}
    write('preview-boards.json', output)
    print({'anchors': len(anchors), 'tastes': len(output), 'calls': 0})


if __name__ == '__main__':
    main()
