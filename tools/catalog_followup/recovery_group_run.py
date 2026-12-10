"""Revised grouping for unattempted products only; no new approval or budget."""
import argparse
import copy
import hashlib
import json
import sqlite3
from common.style_artifact import digest
from common import style_garment_contract as contract
from tools.catalog_final.checkpoint import StopRun
from .audit import ROOT,OUT,read,save,sha
from .expanded_audit import LEDGER
from .recovery_plan import DEST
from .recovery_ledger import RecoveryLedger
from .expanded_revision import BudgetProxy
from . import expanded_run as runner

REVISION=DEST/'grouped-revision'
RUN=DEST/'observation-grouped'
SOURCES=('common/style_garment_contract.py','common/style_target_observation.py','common/style_visible_scope.py',
    'common/style_visible_admission.py','tools/catalog_followup/recovery_group_run.py')


def plan():
    originals=[json.loads(x) for x in (DEST/'recovery-queue.jsonl').read_text().splitlines()]
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        states={r[0]:r[1:] for r in db.execute('SELECT key,status,counts,attempts FROM jobs')}
    jobs=[]
    for old in originals:
        status,counts,attempts=states[old['job_sha256']]
        if counts or attempts or status not in ('pending','unattempted_cohort_quarantine'):continue
        job=copy.deepcopy(old);job['original_expansion_key']=old['job_sha256']
        job['original_queue_record_sha256']=digest(old);job['original_recovery_request']=old
        job['request_prompt']=contract.prompt(job['target_hint'])
        job['binding'].update(prompt_version=contract.VERSION,validation_version=contract.VALIDATION_VERSION,
            prompt_sha256=hashlib.sha256(job['request_prompt'].encode()).hexdigest(),
            schema_sha256=digest(contract.schema()),original_recovery_key=old['job_sha256'])
        job['job_sha256']=digest(job['binding']);jobs.append(job)
    REVISION.mkdir()
    with (REVISION/'queue.jsonl').open('x') as f:
        for job in jobs:f.write(json.dumps(job,ensure_ascii=False)+'\n')
    save(REVISION/'manifest.json',{'version':contract.VERSION,'count':len(jobs),
        'queue_sha256':sha(REVISION/'queue.jsonl'),'scope_amendment_sha256':sha(DEST/'scope-amendment.json'),
        'original_queue_sha256':sha(DEST/'recovery-queue.jsonl'),
        'previous_stop_sha256':sha(DEST/'observation/STOP'),
        'source_sha256':{p:sha(ROOT/p) for p in SOURCES},'attempted_products_retried':0,
        'cause':'global features grouped as null on partial views; local visible evidence retained independently',
        'new_budget':False})
    print(json.dumps({'unattempted_ready':len(jobs),'existing_attempts_preserved':len(originals)-len(jobs)}))


def prepare():
    a=read(DEST/'scope-amendment.json');r=read(REVISION/'manifest.json')
    if sha(REVISION/'queue.jsonl')!=r['queue_sha256'] or sha(DEST/'scope-amendment.json')!=r['scope_amendment_sha256']:
        raise StopRun('grouped_manifest_changed')
    for p,h in r['source_sha256'].items():
        if sha(ROOT/p)!=h:raise StopRun('grouped_source_changed')
    jobs=[json.loads(x) for x in (REVISION/'queue.jsonl').read_text().splitlines()]
    for j in jobs:
        if (sha(ROOT/j['image']['path'])!=j['image']['sha256'] or digest(j['binding'])!=j['job_sha256']
            or j['request_prompt']!=contract.prompt(j['target_hint'])):raise StopRun('grouped_input_changed')
    return a,jobs,{'revision_manifest_sha256':sha(REVISION/'manifest.json'),
        'source_sha256':{p:sha(ROOT/p) for p in runner.SOURCES+SOURCES}}


class UnattemptedProxy(BudgetProxy):
    def claim(self,key):
        mapped=self.key(key)
        # Preserve the prior quarantined event in the immutable run/validation files.
        with self.ledger.db(True) as db:
            row=db.execute('SELECT status,counts,attempts FROM jobs WHERE key=?',(mapped,)).fetchone()
            if row==('unattempted_cohort_quarantine',0,0):
                return db.execute("UPDATE jobs SET status='claimed' WHERE key=? AND counts=0 AND attempts=0",(mapped,)).rowcount==1
        return self.ledger.claim(mapped)
    def status(self,key):
        value=super().status(key)
        return 'pending' if value=='unattempted_cohort_quarantine' else value


def factory(path,plan,a,jobs):
    old=[json.loads(x) for x in (DEST/'recovery-queue.jsonl').read_text().splitlines()]
    return UnattemptedProxy(RecoveryLedger(path,plan,a,old),old,jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--limit',type=int);args=p.parse_args()
    if args.prepare:plan()
    else:
        runner.DEST=DEST;runner.RUN=RUN;runner.prepare=prepare;runner.contract=contract;runner.ExpandedLedger=factory
        runner.run(args.limit)
