"""Unpaid reconciliation of receipts, reservations, identity and the quality stop."""
import json
import sqlite3
from collections import Counter
from common.style_artifact import digest
from .paths import ROOT,OUT,read,save,sha
from .checkpoint import StopRun
from .execution_control import gate_full_run


def main():
    folder=OUT/'full-labeling';plan=read(OUT/'labeling-plan.json')
    queue=[json.loads(s) for s in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()]
    with sqlite3.connect('file:'+(folder/'execution.sqlite3').as_posix()+'?mode=ro',uri=True) as db:
        rows=db.execute('SELECT key,item_id,attempts,actual,reservation FROM jobs').fetchall()
    attempted={r[0]:r for r in rows if r[2]};receipts={p.stem:read(p) for p in (folder/'receipts').glob('*.json')}
    assert len(rows)==9646 and len(attempted)==len(receipts)==50
    assert set(attempted)=={q['job_sha256'] for q in queue[:50]}
    for q in queue[:50]:
        row=receipts[q['job_sha256']]
        assert row['binding']==q['binding'] and row['item_id']==q['item_id']
        assert sha(folder/'inputs'/(q['item_id']+'.image'))==q['image']['sha256']
        assert row['actual_usd']==attempted[q['job_sha256']][3] and row['actual_usd']<=row['reserved_usd']
    assert all(sha(ROOT/h['path'])==h['sha256'] for h in (plan['history'],plan['earlier_separate_experiment']))
    assert sha(OUT/'label-queue.jsonl')==plan['queue_sha256']
    result={'approved_jobs':9646,'attempted_unique':50,'pending':9596,'duplicate_generation_attempts':0,
        'receipt_binding_and_image_hashes':'50 matched','receipt_cost_matches_ledger':True,
        'original_ledgers_unchanged':True,'queue_unchanged':True,'new_provider_calls':0}
    try:gate_full_run(folder,digest(plan),plan['queue_sha256'])
    except StopRun as error:result['continuation_blocked']=str(error)
    else:raise AssertionError('quality stop could be bypassed')
    assert (folder/'STOP').exists()
    save(folder/'final-reconciliation.json',result);print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
