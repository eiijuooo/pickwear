"""Package genuine item assets and response snapshots for loopback-only previews."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SOURCE = ROOT / 'tmp/v1-price-stability-20261125'
REVIEW = ROOT / 'tmp/v1-choice-review-20261125'
OUT = ROOT / 'output/v1-choice-preview-20261125'
VERSION = 'v20261125-0215'


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding='utf-8')


def prepare():
    if (OUT / 'manifest.json').exists():
        raise SystemExit('A completed material set already exists; preserve it')
    OUT.mkdir(exist_ok=True)
    (OUT / 'images').mkdir(exist_ok=True)
    cached = read(SOURCE / 'quality-cached/quality.json')['requests']
    rules = read(SOURCE / 'quality-rules/quality.json')['requests']
    controlled = read(REVIEW / 'outfits.json')
    registry = read(ROOT / 'persona/persona_registry.json')
    data = {'catalog': VERSION, 'scope': '검색: 11/25 실제 HTTP 응답 재생. 코디: 같은 발행본·운영 순수 함수의 고정 후보 오프라인 계산. 저장: 이 미리보기 브라우저 안에서만. 실제 API 연결·AI 호출 없음.',
        'personas': registry['personas'], 'tastes': {k: cached[k]['body'] for k in ('value', 'quality')},
        'photo': cached['photo']['body'], 'keyword': rules['value']['body'],
        'keywordTastes': {k: rules[k]['body'] for k in ('value', 'quality')},
        'boards': read(REVIEW / 'preview-boards.json'), 'evaluation': {},
        'sourceFiles': {str(p.relative_to(ROOT)): sha(p) for p in [SOURCE / 'quality-cached/quality.json',
            SOURCE / 'quality-rules/quality.json', REVIEW / 'outfits.json', REVIEW / 'preview-boards.json']}}
    # Keep taste labels out of participant evaluation payload, not merely hidden CSS.
    mapping = {'walk': {'X': 'quality', 'Y': 'value'}, 'pants': {'X': 'value', 'Y': 'quality'}}
    for case_id, labels in mapping.items():
        case = controlled['cases'][case_id]
        data['evaluation'][case_id] = {'purpose': case['purpose'], 'params': case['params'], 'variants': {}}
        for label, taste in labels.items():
            source = case[taste]
            data['evaluation'][case_id]['variants'][label] = {'sets': source['board']['sets'], 'swaps': source['swaps']}
    data['evaluation']['historical'] = {'purpose': '늦가을 야외에서 오래 걷는 주말 외출',
        'actual_season_input': None, 'set': rules['general']['body']['sets'][2],
        'note': '기존 계절 전체 입력의 실패 후보. 가을로 검색한 결과라고 표시하지 않음.'}
    (REVIEW / 'blind-key.json').write_text(json.dumps(mapping), encoding='utf-8')
    ids = set()
    def collect(x):
        if isinstance(x, dict):
            if isinstance(x.get('item_id'), str) and 'price' in x: ids.add(x['item_id'])
            for v in x.values(): collect(v)
        elif isinstance(x, list):
            for v in x: collect(v)
    collect(data)
    asset_rows = {r['item_id']: r for r in pq.read_table(SOURCE / 'published-data/index' / VERSION / 'assets.snapshot.parquet').to_pylist()}
    manifest = {}; store = None
    for key in sorted(ids):
        paths = [SOURCE / 'visual/assets' / f'{key}.webp',
                 ROOT / 'tmp/v1-candidate-validation-20261124/visual-review/assets' / f'{key}.image',
                 ROOT / 'output/v1-design-preview-20261124/preview-assets' / f'{key}.image']
        prior = next((p for p in paths if p.exists()), None)
        target = OUT / 'images' / f'{key}.image'
        if prior:
            shutil.copy2(prior, target)
        else:
            from common.object_store import ObjectStore
            store = store or ObjectStore()
            target.write_bytes(store.get(asset_rows[key]['thumb_key']))
        manifest[key] = {'sha256': sha(target), 'source': str(prior.relative_to(ROOT)) if prior else 'Existing local MinIO read-only thumbnail'}
    original = ROOT / 'output/railway-demo-20261204/테스트 바지.png'
    shutil.copy2(original, OUT / 'original.png')
    data['original_sha256'] = sha(original)
    save(OUT / 'data.json', data)
    save(OUT / 'manifest.json', {'scope': data['scope'], 'sources': data['sourceFiles'], 'images': manifest,
        'original_sha256': sha(original), 'data_sha256': sha(OUT / 'data.json'),
        'human_evaluators': 0, 'photo_samples': 1, 'outfit_purposes': 2, 'outfit_sets': 12})
    print(json.dumps({'assets': len(ids), 'source': str(OUT), 'provider_calls': 0}))


if __name__ == '__main__':
    prepare()
