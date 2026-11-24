"""Select actual review responses and images for an isolated, read-only preview."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.object_store import ObjectStore
import pyarrow.parquet as pq

SOURCE=ROOT/'tmp/v1-candidate-validation-20261124'
OUT=ROOT/'output/v1-design-preview-20261124'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare():
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'preview-assets').mkdir(exist_ok=True)
    q=read(SOURCE/'quality-fixed/quality.json');m=read(SOURCE/'quality-fixed/matched-outfit/response.json')
    registry=read(ROOT/'persona/persona_registry.json')
    data={'catalog':'v20261119-2200','captured':'2026-11-24 isolated verification; response replay',
        'cases':{x['case']['id']:x['response']['body'] for x in q['cases']},
        'tastes':{k:r['body'] for k,r in q['personalization'].items()},'personas':registry['personas'],
        'board':m['board']['body'],'swap':m['warm']['body'],'anchor':'2383020',
        'sourceFiles':{str(p.relative_to(ROOT)):sha(p) for p in
            [SOURCE/'quality-fixed/quality.json',SOURCE/'quality-fixed/matched-outfit/response.json',ROOT/'persona/persona_registry.json']}}
    ids=set()
    for body in [*data['cases'].values(),*data['tastes'].values()]:
        for key in ('results','similarity_results','personalized_results'):
            ids.update(r['item_id'] for r in body.get(key,[]))
    ids.update(r['item_id'] for rows in data['board']['sets'] for r in rows)
    ids.update(r['item_id'] for r in data['swap']['alternatives'])
    assets={r['item_id']:r for r in pq.read_table(ROOT/'data/index/v20261119-2200/assets.snapshot.parquet').to_pylist()}
    store=None
    for key in ids:
        saved=SOURCE/'visual-review/assets'/f'{key}.image';target=OUT/'preview-assets'/f'{key}.image'
        if saved.exists():shutil.copy2(saved,target)
        else:
            store=store or ObjectStore();target.write_bytes(store.get(assets[key]['object_key']))
    (OUT/'data.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    (OUT/'preview-manifest.json').write_text(json.dumps({'scope':'READ-ONLY RESPONSE REPLAY; not a deployed customer app',
        'source_files':data['sourceFiles'],'data_sha256':sha(OUT/'data.json'),'images':{key:sha(OUT/'preview-assets'/f'{key}.image') for key in sorted(ids)},
        'variants':['a: products first','b: applied conditions first','c: preference comparison first']},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'preview_data_ready':True,'images':len(ids),'data_sha256':sha(OUT/'data.json')}))


if __name__=='__main__':prepare()
