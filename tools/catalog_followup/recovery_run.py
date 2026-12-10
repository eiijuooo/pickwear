"""Run the renewed garment-scope contract within the existing $6 ledger."""
import argparse
import json
from common.style_artifact import digest
from common import style_target_observation as contract
from tools.catalog_final.checkpoint import StopRun
from .audit import ROOT,read,sha
from .recovery_plan import DEST
from .recovery_ledger import RecoveryLedger
from . import expanded_run as runner


def prepare():
    a=read(DEST/'scope-amendment.json')
    if sha(DEST/'recovery-queue.jsonl')!=a['queue_sha256']:raise StopRun('recovery_queue_changed')
    for p,h in a['source_sha256'].items():
        if sha(ROOT/p)!=h:raise StopRun('recovery_source_changed:'+p)
    jobs=[json.loads(x) for x in (DEST/'recovery-queue.jsonl').read_text().splitlines()]
    for j in jobs:
        if (sha(ROOT/j['image']['path'])!=j['image']['sha256'] or digest(j['binding'])!=j['job_sha256']
            or contract.prompt(j['target_hint'])!=j['request_prompt']):raise StopRun('recovery_input_changed')
    return a,jobs,{'amendment_sha256':sha(DEST/'scope-amendment.json'),
        'source_sha256':{p:sha(ROOT/p) for p in runner.SOURCES+('tools/catalog_followup/recovery_run.py','tools/catalog_followup/recovery_ledger.py')}}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int);p.add_argument('--check-only',action='store_true');args=p.parse_args()
    runner.DEST=DEST;runner.RUN=DEST/'observation';runner.prepare=prepare;runner.contract=contract;runner.ExpandedLedger=RecoveryLedger
    if args.check_only:
        _,jobs,_=prepare();print(json.dumps({'ready':len(jobs),'new_calls':0}))
    else:runner.run(args.limit)
