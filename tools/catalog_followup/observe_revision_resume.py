"""Contain the knit/sweat cohort; continue untouched pants without retries."""
import json
from common.style_artifact import digest
from tools.catalog_final.checkpoint import StopRun
from . import observe_revision_run as runner
from .audit import read,sha,ROOT
from .revision_ledger import RevisionLedger
from .input_revision import DEST

PRIOR=DEST/'observation-continuation'
NEXT=DEST/'observation-pants-continuation'
BASE_PREPARE=runner.prepare


class CountedRevisionLedger(RevisionLedger):
    def __init__(self, ledger, originals, revisions):
        super().__init__(ledger,originals,revisions)
        self.counts={}
        for job in revisions:
            path=PRIOR/'token-receipts'/(job['job_sha256']+'.json')
            if not path.exists():continue
            row=read(path)
            if row.get('http_status')!=200 or row.get('binding')!=job['binding']:
                raise StopRun('prior_count_not_same_request')
            if row['job_sha256']!=job['job_sha256'] or row['item_id']!=job['item_id']:
                raise StopRun('prior_count_identity_changed')
            self.counts[job['job_sha256']]=json.loads(row['response_body'])['totalTokens']

    def claim(self,key):
        if super().claim(key):return True
        if key not in self.counts:return False
        with self.ledger.db(True) as db:
            return db.execute("UPDATE jobs SET status='claimed_counted' WHERE key=? AND status='counted' AND counts=1 AND attempts=0",
                (self.key(key),)).rowcount==1

    def prior_count(self,key):return self.counts.get(key)


def prepare():
    plan,jobs,proxy,frozen=BASE_PREPARE()
    evidence=read(DEST/'input-review/knit-containment.json')
    if not evidence.get('continue_pants') or evidence['prior_stop_sha256']!=sha(PRIOR/'STOP'):
        raise StopRun('knit_containment_missing')
    selected=[j for j in jobs if j['item_id'] in set(evidence['allowed_item_ids'])]
    if any(j['target_hint']['category_l1']!='pants' for j in selected):raise StopRun('wrong_resumed_cohort')
    _,originals,_=runner.old_preflight()
    revised=CountedRevisionLedger(proxy.ledger,originals,selected)
    frozen.update(prior_execution_sha256=sha(PRIOR/'execution-manifest.json'),
        containment_sha256=sha(DEST/'input-review/knit-containment.json'),
        prior_count_receipts={p.name:sha(p) for p in (PRIOR/'token-receipts').glob('*.json')},
        wrapper_source_sha256=sha(ROOT/'tools/catalog_followup/observe_revision_resume.py'))
    return plan,selected,revised,frozen


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--pilot',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
    runner.prepare=prepare;runner.RUN=NEXT
    if a.check_only:
        plan,jobs,ledger,_=prepare();print(json.dumps({'selected':len(jobs),'ledger':ledger.stats(),'new_calls':0}))
    else:runner.run(a.pilot)
