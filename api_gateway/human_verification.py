"""Optional, individually mounted review artifact; never opens raw data."""
import csv
from datetime import datetime
from pathlib import Path
REQUIRED={'catalog_version','item_id','attribute','correct','reviewer','reviewed_at','verification_version'}

def read_review(path,catalog_version):
    base={'status':'unverified','value':None,'denominator':None,'attributes':[], 'source':str(path) if path else None}
    if not path or not Path(path).is_file():return {**base,'reason':'artifact_missing'}
    try:
        with Path(path).open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            if not REQUIRED<=set(reader.fieldnames or []):raise ValueError()
            rows=list(reader)
        counts={};seen=set();versions=set()
        for r in rows:
            if r['catalog_version']!=catalog_version or r['correct'] not in ('true','false') or not all(r[k].strip() for k in REQUIRED):raise ValueError()
            datetime.fromisoformat(r['reviewed_at'].replace('Z','+00:00'))
            key=(r['item_id'],r['attribute'])
            if key in seen:raise ValueError()
            seen.add(key);versions.add(r['verification_version'])
            c=counts.setdefault(r['attribute'],[0,0]);c[0]+=1;c[1]+=r['correct']=='false'
        if len(versions)>1:raise ValueError()
        if not rows:return {**base,'status':'no_samples','reason':'no_valid_samples','denominator':0}
        attributes=[{'attribute':k,'sample_count':v[0],'errors':v[1],'error_rate':v[1]/v[0]} for k,v in sorted(counts.items())]
        errors=sum(v[1] for v in counts.values())
        return {**base,'status':'verified','reason':None,'value':errors/len(rows),'denominator':len(rows),
                'attributes':attributes,'catalog_version':catalog_version,'verification_version':next(iter(versions))}
    except (OSError,ValueError,KeyError,csv.Error):return {**base,'status':'invalid','reason':'invalid_review_artifact'}
