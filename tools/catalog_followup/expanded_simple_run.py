"""Resume only never-attempted IDs with the simplified provider grammar."""
import argparse
import json
from common.style_artifact import digest
from tools.catalog_final.checkpoint import StopRun
from .audit import ROOT,OUT,read,sha
from .expanded_audit import DEST,LEDGER
from .expanded_ledger import ExpandedLedger
from .expanded_revision import REVISION,BudgetProxy
from . import expanded_run as runner,observation_local_simple as contract


def prepare():
    a=read(DEST/'scope-amendment.json');r=read(REVISION/'manifest.json')
    if (sha(REVISION/'queue.jsonl')!=r['queue_sha256'] or sha(DEST/'scope-amendment.json')!=r['scope_amendment_sha256']
        or sha(DEST/'expansion-queue.jsonl')!=r['original_queue_sha256']):raise StopRun('revision_manifest_changed')
    for p,h in r['source_sha256'].items():
        if sha(ROOT/p)!=h:raise StopRun('revision_validator_changed')
    jobs=[json.loads(x) for x in (REVISION/'queue.jsonl').read_text().splitlines()]
    for job in jobs:
        if (sha(ROOT/job['image']['path'])!=job['image']['sha256'] or digest(job['binding'])!=job['job_sha256']
            or contract.prompt(job['target_hint'])!=job['request_prompt']):raise StopRun('revision_input_changed')
    frozen={'amendment_sha256':sha(DEST/'scope-amendment.json'),'revision_manifest_sha256':sha(REVISION/'manifest.json'),
        'source_sha256':{p:sha(ROOT/p) for p in runner.SOURCES+('tools/catalog_followup/expanded_simple_run.py','tools/catalog_followup/expanded_revision.py')}}
    return a,jobs,frozen


def ledger_factory(path,plan,amendment,jobs):
    original=[json.loads(x) for x in (DEST/'expansion-queue.jsonl').read_text().splitlines()]
    return BudgetProxy(ExpandedLedger(path,plan,amendment,original),original,jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int);p.add_argument('--check-only',action='store_true');args=p.parse_args()
    runner.RUN=DEST/'observation-grammar-r2';runner.prepare=prepare;runner.contract=contract;runner.ExpandedLedger=ledger_factory
    if args.check_only:
        a,j,f=prepare();print(json.dumps({'ready':len(j),'new_calls':0}))
    else:runner.run(args.limit)
