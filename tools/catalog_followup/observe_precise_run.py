"""Same 413 ledger, fresh requests only, precise target/surface questions."""
import argparse
import json
from . import observe_revision_run as runner, observation_precise as contract
from .audit import ROOT,OUT,read,sha
from .input_revision import DEST
from .revision_ledger import RevisionLedger
from tools.catalog_final.checkpoint import Ledger,StopRun
from common.style_artifact import digest

INPUT=DEST/'precise-input'
RUN=DEST/'observation-precise'


def prepare():
    plan,originals,frozen=runner.old_preflight();manifest=read(INPUT/'manifest.json')
    if sha(INPUT/'queue.jsonl')!=manifest['queue_sha256'] or manifest['original_queue_sha256']!=frozen['queue_sha256']:
        raise StopRun('precise_input_manifest_changed')
    jobs=[json.loads(x) for x in (INPUT/'queue.jsonl').read_text().splitlines()]
    for j in jobs:
        if j['request_prompt']!=contract.prompt(j['target_hint']) or sha(ROOT/j['image']['path'])!=j['image']['sha256']:
            raise StopRun('precise_prompt_or_image_changed')
    ledger=Ledger(OUT/'supplemental-observation/execution.sqlite3',plan,digest(plan))
    proxy=RevisionLedger(ledger,originals,jobs)
    frozen.update(input_manifest_sha256=sha(INPUT/'manifest.json'),
        source_sha256={p:sha(ROOT/p) for p in runner.SOURCES},
        contract_source_sha256=sha(ROOT/'tools/catalog_followup/observation_precise.py'),
        wrapper_sha256=sha(ROOT/'tools/catalog_followup/observe_precise_run.py'),
        prior_semantic_review_sha256=sha(INPUT/'prior-semantic-review.json'),
        original_image_bytes_unchanged=True)
    return plan,jobs,proxy,frozen


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pilot',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
    runner.prepare=prepare;runner.RUN=RUN;runner.contract=contract
    if a.check_only:
        plan,jobs,ledger,_=prepare();print(json.dumps({'ready':len(jobs),'ledger':ledger.stats(),'new_calls':0}))
    else:runner.run(a.pilot)
