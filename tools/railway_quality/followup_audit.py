"""Read-only evidence audit: existing manifest, selected raw products and label boundary."""
import csv
import re
from collections import Counter
from common.catalog import Catalog
from common.style_policy import policy
from .followup_paths import *

PRODUCT_FIELDS=('item_id','name','price','price_basis','price_checked_at','gender','category_l1','category_l2',
                'color','fit','season','sleeve','thickness','is_bundle','curation_reasons','source_image_url','product_url')


def main():
    manifest=read(PREVIOUS/'deployment-manifest.json')
    entries=[manifest['source_archive'],*manifest['artifacts'].values(),*manifest['evidence'].values(),
             manifest['frontend']['html'],*manifest['frontend']['assets']]
    assert all(sha(ROOT/e['path'])==e['sha256'] for e in entries)
    cat=Catalog(SNAPSHOT);live=read(PREVIOUS/'actual-candidates.json');ids=set()
    for case in live['cases']:
        ids.update(i['item_id'] for s in case['board']['sets'] for i in s)
        ids.update(i['item_id'] for s in case['swaps'] for i in s['result']['alternatives'])
    for response in read(PREVIOUS/'browser-candidate.json')['responses']:
        b=response['body'];ids.update(i['item_id'] for i in b.get('alternatives',[]))
        ids.update(i['item_id'] for i in b.get('similarity_results',[]))
        ids.update(i['item_id'] for s in b.get('sets',[]) for i in s)
    ids.update(('1685307','1841337','4294836','1370888','1797622'))
    rows={k:{f:cat.items[k].get(f) for f in PRODUCT_FIELDS} for k in sorted(ids)}
    units={k:r for k,r in rows.items() if re.search(r'\[\s*\d+\s*팩\s*\]|\d+\s*PACK|\d+\+\d+',r['name'],re.I)}
    raw={}
    with (ROOT/'data/raw/handoff/products.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['id'] in units:raw[r['id']]=r
    backup={};p=ROOT/'data/raw/handoff/pickwear_db_backup.ndjson/pickwear_db_backup.ndjson'
    with p.open(encoding='utf8') as f:
        for line in f:
            if '1685307' not in line:continue
            row=json.loads(line)
            if row.get('table')=='ff_products' and str(row['row'].get('id'))=='1685307':backup=row;break
    delta=read(PREVIOUS/'label-delta-candidate.json');street=[]
    for k,r in delta['items'].items():
        s=r['styles']['street']
        if s['degree']>=2:street.append({'item_id':k,'degree':s['degree'],'support':s['support'],
            'counter':s['counter'],'families':s['families'],'raw_sha256':r['raw_sha256'],
            'catalog':rows.get(k,{f:cat.items[k].get(f) for f in PRODUCT_FIELDS})})
    save(OUT/'product-audit.json',{'at':now(),'previous_source':manifest['source_sha'],'manifest_hashes_valid':len(entries),
        'catalog':cat.version,'examined_ids':sorted(ids),'products':rows,'multipack_candidates':units,
        'raw_products':raw,'raw_1685307':backup,'new_supplier_calls':0})
    save(OUT/'style-boundary-audit.json',{'policy':policy(),'street_candidates':street,
        'published_nine_unchanged':sha(PUBLISHED),'human_new_reviewed':0})
    print({'examined':len(ids),'multipacks':list(units),'raw_backup_found':bool(backup),'street_candidates':len(street)})


if __name__=='__main__':main()
