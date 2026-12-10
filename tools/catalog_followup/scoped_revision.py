"""Question-bound scope for still-unattempted products; same ledger and approval."""
import copy
import hashlib
import json
import sqlite3
from common.style_artifact import digest
from .audit import ROOT,save,sha
from .expanded_audit import DEST,LEDGER
from . import observation_scoped as contract

REVISION=DEST/'scoped-revision'


def main():
    original=[json.loads(x) for x in (DEST/'expansion-queue.jsonl').read_text().splitlines()]
    with sqlite3.connect('file:'+str(LEDGER)+'?mode=ro',uri=True) as db:
        states={r[0]:r[1:] for r in db.execute('SELECT key,status,counts,attempts FROM jobs')}
    jobs=[];deferred=[]
    for old in original:
        if states[old['job_sha256']]!=('pending',0,0):continue
        if old.get('prior_target',{}).get('status') in ('ambiguous','not_visible'):
            deferred.append({'item_id':old['item_id'],'reason':'same_input_target_not_identifiable_no_new_angle'});continue
        job=copy.deepcopy(old);local=contract.local_only(job)
        job['original_expansion_key']=old['job_sha256'];job['original_queue_record_sha256']=digest(old)
        job['request_prompt']=contract.prompt(job['target_hint'],local)
        job['binding'].update(prompt_version=contract.VERSION,validation_version=contract.VALIDATION_VERSION,
            prompt_sha256=hashlib.sha256(job['request_prompt'].encode()).hexdigest(),
            schema_sha256=digest(contract.schema(local)),local_only=local,
            original_expansion_key=old['job_sha256'])
        job['job_sha256']=digest(job['binding']);jobs.append(job)
    REVISION.mkdir()
    with (REVISION/'queue.jsonl').open('x') as f:
        for job in jobs:f.write(json.dumps(job,ensure_ascii=False)+'\n')
    save(REVISION/'input-deferred.json',deferred)
    save(REVISION/'manifest.json',{'version':contract.VERSION,'count':len(jobs),'local_only':sum(j['binding']['local_only'] for j in jobs),
        'queue_sha256':sha(REVISION/'queue.jsonl'),'original_queue_sha256':sha(DEST/'expansion-queue.jsonl'),
        'scope_amendment_sha256':sha(DEST/'scope-amendment.json'),
        'source_sha256':{p:sha(ROOT/p) for p in ('tools/catalog_followup/observation_scoped.py','common/style_visible_scope.py')},
        'previous_attempts_not_retried':True,'previous_stop_sha256':sha(DEST/'observation-grammar-r2/STOP'),
        'new_budget':False,'inferred_features_removed':False,'question_scope_before_generation':True})
    print(json.dumps({'ready':len(jobs),'local_only':sum(j['binding']['local_only'] for j in jobs),'deferred':len(deferred)}))


if __name__=='__main__':main()
