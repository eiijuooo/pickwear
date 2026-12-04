"""Offline manual prices: template -> plan -> build -> explicit activate/rollback."""
import argparse
import json
import os
from pathlib import Path
import sys
import pyarrow.parquet as pq
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common.object_store import ObjectStore
from data_pipeline.price_contract import INPUT_SCHEMA, make_plan, digest, price_values
from data_pipeline.price_catalog import folder, build, activate, rollback
from data_pipeline.state import write_json


def exclusive_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)


def template(data, ids, destination):
    version = (data/'index/current').read_text().strip();base = folder(data,version)
    items = {r['item_id']:r for r in pq.read_table(base/'items.parquet').to_pylist()}
    if any(k not in items for k in ids):raise ValueError('unknown_target_id')
    result = {'schema':INPUT_SCHEMA,'base_version':version,'test_only':False,'observations':[]}
    for key in sorted(set(ids)):
        row=items[key]
        result['observations'].append({'item_id':key,'name':row['name'],'status':'pending',
            'last_confirmed':price_values(row),'price':None,'list_price':None,'discount_rate':None,
            'checked_at':None,'source_url':row['product_url'],'evidence_file':None,'evidence_sha256':None})
    exclusive_json(destination,result)
    return {'status':'template_created','items':len(result['observations']),'path':str(destination)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-root',type=Path,required=True)
    sub=p.add_subparsers(dest='command',required=True)
    t=sub.add_parser('template');t.add_argument('--ids',required=True);t.add_argument('--output',type=Path,required=True)
    t=sub.add_parser('plan');t.add_argument('--input',type=Path,required=True);t.add_argument('--output',type=Path,required=True)
    t=sub.add_parser('build');t.add_argument('--plan',type=Path,required=True);t.add_argument('--input',type=Path,required=True);t.add_argument('--version',required=True)
    t=sub.add_parser('activate');t.add_argument('--version',required=True);t.add_argument('--reviewed-plan-sha',required=True);t.add_argument('--expected-current',required=True);t.add_argument('--store-settings',type=Path,required=True)
    t=sub.add_parser('rollback');t.add_argument('--from-version',required=True);t.add_argument('--store-settings',type=Path,required=True)
    a=p.parse_args();data=a.data_root.resolve()
    if a.command=='template':r=template(data,a.ids.split(','),a.output)
    elif a.command=='plan':
        version=(data/'index/current').read_text().strip();base=folder(data,version)
        plan=make_plan(base,a.input,pq.read_table(base/'items.parquet').to_pylist());exclusive_json(a.output,plan)
        r={'status':'planned','changed':plan['changed_count'],'failed_retained':len(plan['failures']),
           'plan_sha256':digest(a.output),'test_only':plan['test_only']}
    elif a.command=='build':r={'status':'candidate_built','path':str(build(data,a.version,a.plan,a.input))}
    else:
        # Explicit settings file: never silently use the local production .env.
        settings=dotenv_values(a.store_settings)
        required=('OBJECT_STORE_ENDPOINT','OBJECT_STORE_BUCKET','OBJECT_STORE_ACCESS_KEY','OBJECT_STORE_SECRET_KEY')
        if not all(settings.get(k) for k in required):raise ValueError('explicit_store_settings_required')
        store=ObjectStore({k:settings[k] for k in required})
        if a.command=='activate':r=activate(data,a.version,a.reviewed_plan_sha,a.expected_current,store)
        else:r=rollback(data,a.from_version,store)
    print(json.dumps(r,ensure_ascii=False))


if __name__=='__main__':main()
