"""Map a revised unattempted input onto its original durable budget row."""
from common.style_artifact import digest
from tools.catalog_final.checkpoint import StopRun


class RevisionLedger:
    def __init__(self, ledger, originals, revisions):
        self.ledger=ledger
        self.keys={}
        by_key={j['job_sha256']:j for j in originals}
        ids=set()
        for job in revisions:
            key=job['original_job_sha256'];old=by_key.get(key)
            if (not old or old['item_id']!=job['item_id'] or job['item_id'] in ids
                    or digest(old)!=job['original_queue_record_sha256']
                    or digest(job['binding'])!=job['job_sha256']
                    or job['binding'].get('original_job_sha256')!=key
                    or old['image']!=job['image'] or old['target_hint']!=job['target_hint']):
                raise StopRun('revision_outside_original_input_scope')
            ids.add(job['item_id']);self.keys[job['job_sha256']]=key
        # Deliberately no initialize/INSERT. This is still the same 413 rows.
        with ledger.db() as db:
            rows={r[0]:r[1] for r in db.execute('SELECT key,item_id FROM jobs')}
        if set(rows)!=set(by_key) or any(rows[k]!=j['item_id'] for k,j in by_key.items()):
            raise StopRun('original_ledger_identity_mismatch')

    def key(self,key):
        if key not in self.keys:raise StopRun('unknown_revision_key')
        return self.keys[key]

    def claim(self,key):
        original=self.key(key)
        with self.ledger.db(True) as db:
            return db.execute("UPDATE jobs SET status='claimed' WHERE key=? AND status='pending' AND counts=0 AND attempts=0",(original,)).rowcount==1

    def prior_count(self,key):
        self.key(key)
        return None  # A changed request can never reuse an old countTokens result.

    def reserve_count(self,key):return self.ledger.reserve_count(self.key(key))
    def counted(self,key,tokens):return self.ledger.counted(self.key(key),tokens)
    def reserve_generation(self,key,reserved):return self.ledger.reserve_generation(self.key(key),reserved)
    def finish_generation(self,key,status,actual):return self.ledger.finish_generation(self.key(key),status,actual)
    def finish_job(self,key,status,details=None):return self.ledger.finish_job(self.key(key),status,details)
    def stats(self):return self.ledger.stats()
