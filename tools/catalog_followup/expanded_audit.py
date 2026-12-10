"""Full source partition and bounded continuation list; no provider calls."""
from collections import Counter
from pathlib import Path
import json
import sqlite3
from common.catalog_eligibility import classify
from common.catalog_exercise import VERSION
from common.catalog_stages import stages
from .audit import ROOT, OUT, read, save, sha

DEST = ROOT/'output/catalog-maintenance-20261209-r4'
PRIOR = ROOT/'output/catalog-maintenance-20261208-r3'
MAX_ADDITIONAL = 1167
LEDGER = OUT/'supplemental-observation/execution.sqlite3'


def main():
    DEST.mkdir(exist_ok=True)
    rows = [json.loads(x) for x in (OUT/'decisions.jsonl').read_text().splitlines()]
    new = []
    for old in rows:
        decision = classify(old['source_row'], VERSION)
        new.append(dict(old, previous_decision=old['decision'], decision=decision,
            stages=stages(decision), changed=old['decision']['status']!=decision['status']))
    path = DEST/'decisions.jsonl'
    with path.open('x') as f:
        for row in new:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')
    old_inventory = read(OUT/'reobservation-image-inventory.json')
    prior = {r['item_id']:r for r in read(PRIOR/'reconciliation.json')['rows']}
    used = {k for k,r in prior.items() if r['state'] in ('style_evidence','neutral_basic','outside_supported')}
    old_remaining = {r['item_id'] for r in old_inventory}-used
    assert len(old_remaining) == MAX_ADDITIONAL
    eligible = {r['item_id'] for r in new if r['stages']['label']}
    catalog = {r['item_id']:r for r in new}
    targets=[]; unavailable=[]
    for row in old_inventory:
        key=row['item_id']
        if key not in old_remaining:continue
        old=prior.get(key)
        entry={'item_id':key,'request_kind':'reobservation' if old and old['attempts'] else 'new_in_expansion',
            'previous_additional_generation_attempts':old['attempts'] if old else 0,
            'previous_work':row['work_group'],'previous_issues':old.get('issues',[]) if old else row['reasons'],
            'previous_request':old,'image_candidates':row.get('files',[]),
            'registered_image':row.get('existing_image'),
            'target_hint':{k:catalog[key]['source_row'].get(k) for k in ('category_l1','category_l2','sub_category_raw','color')},
            'input_improvement':'new attribute visibility contract; exact target and localized evidence; no silhouette or neutral inference from partial views'}
        if key in eligible:targets.append(entry)
        else:unavailable.append({'item_id':key,'reason':catalog[key]['decision']})
    save(DEST/'expanded-targets.json',targets)
    save(DEST/'excluded-from-expansion.json',unavailable)
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        prior_rows=db.execute('SELECT * FROM jobs ORDER BY key').fetchall()
        destination=sqlite3.connect(DEST/'ledger-before.sqlite3')
        db.backup(destination);destination.close()
    save(DEST/'ledger-before-rows.json',prior_rows)
    summary={'policy_version':VERSION,'original_count':len(new),
        'partition':dict(Counter(r['decision']['status'] for r in new)),
        'service_and_price_count':sum(r['stages']['search'] for r in new),
        'single_label_count':len(eligible),'packs_search_only':sum(r['stages']['search'] and not r['stages']['label'] for r in new),
        'changed_status':sum(r['changed'] for r in new),
        'previous_published_removed':sorted(r['item_id'] for r in new if r['existing_label'] and not r['stages']['label']),
        'preserved_prior_candidates':len(used & eligible),
        'prior_candidate_now_ineligible':sorted(used-eligible),
        'expanded_targets':len(targets),'request_kinds':dict(Counter(r['request_kind'] for r in targets)),
        'removed_from_1167':len(unavailable),
        'decisions_sha256':sha(path),'target_list_sha256':sha(DEST/'expanded-targets.json'),
        'ledger_before_sha256':sha(DEST/'ledger-before.sqlite3'),
        'automatic_classification_not_human_review':True,'published':False,'new_AI_calls':0}
    save(DEST/'eligibility-summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
