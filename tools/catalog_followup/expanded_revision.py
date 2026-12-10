"""New grammar for NEVER-generated products, bound to the existing budget rows."""
import copy
import json
import sqlite3
from common.style_artifact import digest
from tools.catalog_final.checkpoint import StopRun
from .audit import ROOT,read,save,sha
from .expanded_audit import DEST,LEDGER
from . import observation_local_simple as contract

REVISION=DEST/'grammar-revision'


def main():
    original=[json.loads(x) for x in (DEST/'expansion-queue.jsonl').read_text().splitlines()]
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        states={r[0]:r[1:] for r in db.execute('SELECT key,status,counts,attempts FROM jobs')}
    jobs=[]
    for old in original:
        if states[old['job_sha256']]!=('pending',0,0):continue
        job=copy.deepcopy(old);job['original_expansion_key']=old['job_sha256']
        job['original_queue_record_sha256']=digest(old)
        job['binding'].update(prompt_version=contract.VERSION,schema_sha256=digest(contract.schema()),
            original_expansion_key=old['job_sha256'])
        job['job_sha256']=digest(job['binding']);jobs.append(job)
    REVISION.mkdir()
    with (REVISION/'queue.jsonl').open('x') as f:
        for job in jobs:f.write(json.dumps(job,ensure_ascii=False)+'\n')
    save(REVISION/'manifest.json',{'version':contract.VERSION,'count':len(jobs),
        'queue_sha256':sha(REVISION/'queue.jsonl'),'original_queue_sha256':sha(DEST/'expansion-queue.jsonl'),
        'scope_amendment_sha256':sha(DEST/'scope-amendment.json'),
        'source_sha256':{p:sha(ROOT/p) for p in ('tools/catalog_followup/observation_local_simple.py','common/style_visible_scope.py')},
        'previous_generation_failures_not_retried':12,'strict_server_validation_unchanged':True,
        'new_budget':False,'original_stop_sha256':sha(DEST/'observation/STOP')})
    print(json.dumps({'unattempted_ready':len(jobs),'failed_not_retried':len(original)-len(jobs)}))


class BudgetProxy:
    def __init__(self,ledger,originals,jobs):
        self.ledger=ledger;self.mapping={};old={j['job_sha256']:j for j in originals}
        for job in jobs:
            key=job['original_expansion_key'];source=old[key]
            if (source['item_id']!=job['item_id'] or source['image']!=job['image']
                or digest(source)!=job['original_queue_record_sha256']):raise StopRun('grammar_revision_input_changed')
            self.mapping[job['job_sha256']]=key
    def key(self,k):
        if k not in self.mapping:raise StopRun('outside_grammar_revision')
        return self.mapping[k]
    def status(self,k):
        with self.ledger.db() as db:return db.execute('SELECT status FROM jobs WHERE key=?',(self.key(k),)).fetchone()[0]
    def claim(self,k):return self.ledger.claim(self.key(k))
    def prior_count(self,k):return self.ledger.prior_count(self.key(k))
    def reserve_count(self,k):return self.ledger.reserve_count(self.key(k))
    def counted(self,k,v):return self.ledger.counted(self.key(k),v)
    def reserve_generation(self,k,v):return self.ledger.reserve_generation(self.key(k),v)
    def finish_generation(self,k,s,v):return self.ledger.finish_generation(self.key(k),s,v)
    def finish_job(self,k,s,v=None):return self.ledger.finish_job(self.key(k),s,v)
    def stats(self):return self.ledger.stats()


if __name__=='__main__':main()
