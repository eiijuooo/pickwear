"""Read all source rows, not only a demonstration sample."""
import re,json
from collections import Counter
import pyarrow.parquet as pq
from common.catalog_eligibility import classify
from .paths import *

def main():
    rows=pq.read_table(BASE/'items.parquet').to_pylist()
    selected=[]
    for row in rows:
        if re.search(r'레깅|레킹|타이[즈츠]|leggings?|tights?',row['name']+' '+str(row.get('sub_category_raw')),re.I):
            selected.append({k:row.get(k) for k in ['item_id','name','category_l1','sub_category_raw','slot','curation_status','has_image','price','source_image_url']}|{'decision':classify(row)})
    old=read(LIVE/'catalog/index/v20261203-1800/eligibility.json')
    result={'source_count':len(rows),'source_file_sha256':sha(BASE/'items.parquet'),'operating_count':len(old['eligible']),'matched':selected,'current_classification':dict(Counter(classify(r)['status'] for r in rows)),
            'not_yet_blocked':[r for r in selected if r['item_id'] in old['eligible']],
            'non_bottom':[r for r in selected if r['slot']!='bottom']}
    save(OUT/'initial-detection.json',result)
    print(json.dumps({k:result[k] for k in ['source_count','operating_count','current_classification','not_yet_blocked','non_bottom']},ensure_ascii=False))
    print(json.dumps({'matched_total':len(selected),'category_counts':dict(Counter(r['sub_category_raw'] for r in selected))},ensure_ascii=False))

if __name__=='__main__':main()
