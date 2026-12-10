"""Resume only visible ordinary pants after isolating closure/knit boundaries."""
import argparse
import json
from . import observe_revision_run as runner
from .input_revision import DEST
from .observe_screening import SWEAT_QUESTION
from .audit import read,sha,ROOT
from .revision_ledger import RevisionLedger
from tools.catalog_final.checkpoint import StopRun

PRIOR=DEST/'observation-pants-continuation'
RUN=DEST/'observation-visible-pants'
BASE_PREPARE=runner.prepare


def prepare():
    plan,jobs,proxy,frozen=BASE_PREPARE()
    decision=read(DEST/'input-review/closure-containment.json')
    if not decision.get('continue_visible_sweat_pants') or decision['stop_sha256']!=sha(PRIOR/'STOP'):
        raise StopRun('closure_containment_missing')
    selected=[j for j in jobs if j['question']==SWEAT_QUESTION]
    if sorted(j['item_id'] for j in selected)!=sorted(decision['allowed_item_ids']):
        raise StopRun('cohort_expansion')
    _,originals,_=runner.old_preflight()
    revised=RevisionLedger(proxy.ledger,originals,selected)
    frozen.update(containment_sha256=sha(DEST/'input-review/closure-containment.json'),
        prior_execution_sha256=sha(PRIOR/'execution-manifest.json'),
        wrapper_source_sha256=sha(ROOT/'tools/catalog_followup/observe_visible_pants.py'))
    return plan,selected,revised,frozen


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pilot',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
    runner.prepare=prepare;runner.RUN=RUN
    if a.check_only:
        plan,jobs,ledger,_=prepare();print(json.dumps({'selected':len(jobs),'ledger':ledger.stats(),'new_calls':0}))
    else:runner.run(a.pilot)
