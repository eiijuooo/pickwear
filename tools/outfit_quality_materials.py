"""Finite offline quality comparison, existing thumbnails, no application deployment."""
import hashlib
import html
import json
from pathlib import Path
import shutil
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from choice_review_data import DATA, VERSION, denied, read

OUT = ROOT / 'tmp/v1-quality-options-20261126'
PUBLIC = ROOT / 'output/v1-choice-preview-20261125'
DEST = PUBLIC / 'quality-options-20261126'
ANCHOR = '1734014'
BUDGET = 200000
SET_COUNT = 3
SWAP_LIMIT = 6
CROSS_LIMIT = 20
LABELS = {'current': '현재 규칙',
          'existing_no_outer': '기존 아우터 제외', 'budget_top_proposal': '상의 보충 검토안'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    assert not DEST.exists(), 'Preserve previous materials'
    connect, create = socket.socket.connect, socket.create_connection
    socket.socket.connect, socket.create_connection = denied, denied
    from rec_models.catalog import RecCatalog
    from rec_models.profile import persona_fit
    from api_gateway.outfit import build_outfit_sets, swap_outfit
    from api_gateway.outfit_pool import eligible
    from search_engine.config import DEFAULT_MODES
    catalog = RecCatalog(DATA, ROOT / 'persona/persona_registry.json')
    assert catalog.version == VERSION
    LABELS.update({p['key']: p['name'] for p in read(ROOT / 'persona/persona_registry.json')['personas']})
    controlled = read(ROOT / 'tmp/v1-choice-review-20261125/outfits.json')
    comparison = read(OUT / 'comparison.json')
    extra = {'scope': 'Network-denied pure functions; existing include_outer=no with fall modes',
             'provider_calls': 0, 'catalog': VERSION, 'runs': {}}
    for taste in ('value', 'quality'):
        candidates = controlled['cases']['pants'][taste]['ranked']['recommendations']
        fits = persona_fit(catalog, {taste: 1.0})
        params = {'user_id': 'offline-preview', 'anchor_item_id': ANCHOR, 'budget': BUDGET,
                  'set_count': SET_COUNT, 'target_audience': 'men', 'season': 'fall', 'include_outer': 'no'}
        extra['runs'][taste] = {}
        for mode in ('soft', 'filter'):
            modes = {**DEFAULT_MODES, 'SEASON': mode}
            ids = [r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']], params, modes)
                   and r['item_id'] in catalog.positions][:CROSS_LIMIT]
            matrix = {a: {b: float(catalog.matrix[catalog.positions[a]] @ catalog.matrix[catalog.positions[b]]) for b in ids} for a in ids}
            matrix[ANCHOR] = dict(zip(catalog.ids, map(float, catalog.matrix @ catalog.matrix[catalog.positions[ANCHOR]])))
            board = build_outfit_sets(catalog.items, candidates, params, modes=modes, persona_fits=fits, similarities=matrix)
            pools = board.pop('_pools')
            swaps = []
            for rows in board['sets']:
                assert sum(r['price'] for r in rows) == rows[0]['set_total_price'] <= BUDGET
                assert [r['item_id'] for r in rows if r['locked']] == [ANCHOR]
                swaps.append(swap_outfit(catalog.items, pools,
                    {**params, 'item_ids': [r['item_id'] for r in rows], 'swap_slot': 'top', 'limit': SWAP_LIMIT},
                    modes=modes, similarities=matrix))
            extra['runs'][taste][mode] = {'params': params, 'modes': modes, 'board': board, 'swaps': swaps,
                'summary': {'sets': len(board['sets']), 'swappable_top_sets': sum(bool(s['alternatives']) for s in swaps),
                            'top_ids': [r['item_id'] for s in board['sets'] for r in s if r['slot'] == 'top'],
                            'sleeveless_ids': [r['item_id'] for s in board['sets'] for r in s if r.get('sleeve') == 'sleeveless']}}
    (OUT / 'season-no-outer.json').write_text(json.dumps(extra, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    socket.socket.connect, socket.create_connection = connect, create
    DEST.mkdir()
    cases = []
    # Stable concealed labels, not an assertion of randomized human evaluation.
    assignments = [('quality', 'budget_top_proposal'), ('value', 'current'), ('quality', 'existing_no_outer'),
                   ('value', 'budget_top_proposal'), ('quality', 'current'), ('value', 'existing_no_outer')]
    for index, (taste, method) in enumerate(assignments):
        cases.append({'label': chr(ord('A') + index), 'taste': taste, 'method': method,
                      'run': comparison['missing_top'][taste][method]})
    identifiers = set()
    def collect(value):
        if isinstance(value, dict):
            if isinstance(value.get('item_id'), str) and 'price' in value:
                identifiers.add(value['item_id'])
            for v in value.values(): collect(v)
        elif isinstance(value, list):
            for v in value: collect(v)
    collect(cases); collect(extra)
    # Only finite results/alternatives; published source is read-only.
    import pyarrow.parquet as pq
    assets = {r['item_id']: r for r in pq.read_table(DATA / 'index' / VERSION / 'assets.snapshot.parquet').to_pylist()}
    prepared, store = {}, None
    for ident in sorted(identifiers):
        target = PUBLIC / 'images' / (ident + '.image')
        if target.exists():
            prepared[ident] = {'sha256': digest(target), 'source': 'existing preview thumbnail'}
            continue
        sources = [ROOT / 'tmp/v1-price-stability-20261125/visual/assets' / (ident + '.webp'),
                   ROOT / 'output/v1-design-preview-20261124/preview-assets' / (ident + '.image')]
        prior = next((p for p in sources if p.exists()), None)
        if prior:
            shutil.copy2(prior, target)
        else:
            from common.object_store import ObjectStore
            store = store or ObjectStore()
            target.write_bytes(store.get(assets[ident]['thumb_key']))
        prepared[ident] = {'sha256': digest(target), 'source': str(prior.relative_to(ROOT)) if prior else 'existing local MinIO read-only'}
    esc = lambda value: html.escape(str(value))
    money = lambda value: f'{value:,}원'
    slots = {'top': '상의', 'bottom': '바지', 'outer': '아우터'}
    def card(item):
        return f'<article class="item"><img loading="lazy" src="../images/{esc(item["item_id"])}.image" alt="{esc(item["name"])}"><p>{slots[item["slot"]]} · {"고정" if item.get("locked") else "교체 대상"}</p><b>{esc(item["name"])}</b><p>{money(item["price"])} · {esc(item["item_id"])}</p></article>'
    def board(rows, swap=None):
        alternatives = (swap or {}).get('alternatives', [])
        return '<div class="set"><p>합계 '+money(rows[0]['set_total_price'])+'</p><div class="items">'+''.join(card(i) for i in rows)+'</div><p>'+('상의 없음' if not any(r['slot']=='top' for r in rows) else f'상의 교체 대안 {len(alternatives)}개')+'</p>'+('<details><summary>실제 상의 대안 보기</summary><div class="items">'+''.join(card(i) for i in alternatives)+'</div></details>' if alternatives else '')+'</div>'
    parts = ['<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>코디 품질 비교</title><link rel="stylesheet" href="style.css"><main>',
             '<h1>같은 바지·20만원에서 고를 조합</h1><p>목표: 이 바지로 늦가을 주말에 산책하고 카페에 가기. 그대로 입을지, 한 벌을 바꿀지 골라 보세요.</p>',
             '<p class="notice">오프라인 계산 자료 · 카탈로그 v20261125-0215 · 실제 API 연결 아님 · 운영 미반영 · 사람 평가 아직 0명. 조합에 아우터가 없을 때의 보온도 따로 판단해 주세요.</p>',
             '<p><a href="../review.html#photo">기존 사진 1장·순위 가린 선택표</a> · <a href="http://127.0.0.1:19683/">현재 실제 연결 후보</a></p>',
             '<p>각 조합에 ‘그대로 입겠다 / 한 벌 바꾸면 입겠다 / 고를 조합이 없다’와 이유를 별도로 적어 주세요. 이 페이지에는 응답을 자동으로 채우지 않습니다.</p>']
    for case in cases:
        parts.append('<section><h2>묶음 '+case['label']+'</h2><div class="sets">')
        for index, rows in enumerate(case['run']['board']['sets']):
            parts.append('<section><h3>'+case['label']+str(index+1)+'</h3>'+board(rows, case['run']['swaps'][index])+'</section>')
        parts.append('</div><details><summary>판단 후 조건·집계 확인</summary><p>'+esc(LABELS[case['taste']]+' 100% · '+LABELS[case['method']])+'</p><pre>'+esc(json.dumps(case['run']['summary'], ensure_ascii=False, indent=2))+'</pre></details></section>')
    parts.append('<section id="season"><h2>가을 필터만으로 민소매가 없어지는가</h2><p>아우터 제외·고가 바지 고정·20만원에서 filter 모드로 계산한 결과입니다. 계절 속성 일치가 보온이나 착용 의향을 뜻하지 않습니다.</p>')
    for taste in ('value', 'quality'):
        run = extra['runs'][taste]['filter']
        parts.append('<h3>'+esc(LABELS[taste])+'</h3>')
        for index, rows in enumerate(run['board']['sets']): parts.append(board(rows, run['swaps'][index]))
    parts.append('</section><p>상의 보충안·계절 강화안은 사용자 결정 전까지 앱에 반영하지 않습니다. 구매·착용 선택과 새 사진 정확도는 미확인입니다.</p></main></html>')
    (DEST / 'index.html').write_text('\n'.join(parts), encoding='utf-8')
    (DEST / 'style.css').write_text('body{margin:0;background:#f4f7f5;color:#20382f;font:16px/1.6 system-ui,sans-serif}main{max-width:1380px;margin:auto;padding:24px}section{margin:32px 0}a{color:#235c4b}h1{line-height:1.25}.notice{background:#fff2d8;padding:16px}.sets{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}.set{border:1px solid #c8d7ce;border-radius:12px;background:white;padding:16px}.items{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.item{min-width:0}.item img{width:100%;height:220px;object-fit:contain;background:#eee}.item b{font-size:14px;overflow-wrap:anywhere}.item p{font-size:13px;margin:6px 0}details{margin:16px 0}summary{cursor:pointer;padding:12px;background:#e6eee9}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}@media(max-width:700px){main{padding:14px}.sets{grid-template-columns:1fr}.item img{height:190px}}', encoding='utf-8')
    form = ['case\tchoice\tchange_item_id\talternative_item_id_or_none\treason\tseen_conditions_before_answer\tevaluator_id']
    for case in cases:
        for index in range(len(case['run']['board']['sets'])): form.append(f'{case["label"]}{index+1}\t\t\t\t\t\t')
    (OUT / 'wear-choice-template.tsv').write_text('\n'.join(form)+'\n', encoding='utf-8-sig')
    manifest = {'scope': 'offline proposal review, not application', 'catalog': VERSION, 'provider_calls': 0,
                'human_evaluators': 0, 'source_hashes': {p.name: digest(p) for p in (OUT/'comparison.json', OUT/'season-no-outer.json')},
                'materials': {p.name: digest(p) for p in DEST.iterdir() if p.is_file()}, 'images': prepared}
    (DEST / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'url': 'http://127.0.0.1:19681/quality-options-20261126/index.html', 'outfit_cards': len(cases)*SET_COUNT,
                     'images': len(identifiers), 'no_outer_fall': {t: {m:r['summary'] for m,r in runs.items()} for t,runs in extra['runs'].items()}},ensure_ascii=False))


if __name__ == '__main__':
    main()
