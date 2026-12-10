"""Append one approved request/product to the SAME global transactional budget."""
import json
from common.style_artifact import digest
from tools.catalog_final.checkpoint import Ledger,StopRun


class ExpandedLedger(Ledger):
    def __init__(self,path,original_plan,amendment,jobs):
        super().__init__(path,original_plan,digest(original_plan))
        self.limits=amendment['limits']
        self.keys={j['job_sha256'] for j in jobs}
        self.amendment_sha=digest(amendment)
        ids=[j['item_id'] for j in jobs]
        if (not amendment.get('approved') or len(ids)!=len(set(ids))
            or len(ids)>self.limits['max_additional_generation_attempts']
            or self.limits['max_generation_attempts']!=1449 or self.limits['max_usd']!=6):
            raise StopRun('invalid_expansion_approval')
        with self.db(True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS scope_amendments (version TEXT PRIMARY KEY,sha256 TEXT NOT NULL,body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS expanded_requests (item_id TEXT PRIMARY KEY,key TEXT UNIQUE NOT NULL,amendment_sha256 TEXT NOT NULL,kind TEXT NOT NULL)')
            prior=db.execute('SELECT sha256 FROM scope_amendments WHERE version=?',(amendment['version'],)).fetchone()
            if prior and prior[0]!=self.amendment_sha:raise StopRun('amendment_changed')
            if not prior:
                attempts,cost=db.execute('SELECT SUM(attempts),SUM(COALESCE(actual,reservation)) FROM jobs').fetchone()
                if attempts!=amendment['prior_generation_attempts'] or abs(cost-amendment['prior_known_usd'])>1e-10:
                    raise StopRun('prior_ledger_changed_before_expansion')
                db.execute('INSERT INTO scope_amendments VALUES(?,?,?)',(amendment['version'],self.amendment_sha,json.dumps(amendment)))
            for j in jobs:
                old=db.execute('SELECT key,amendment_sha256 FROM expanded_requests WHERE item_id=?',(j['item_id'],)).fetchone()
                if old and old!=(j['job_sha256'],self.amendment_sha):raise StopRun('duplicate_expanded_product')
                db.execute('INSERT OR IGNORE INTO expanded_requests VALUES(?,?,?,?)',
                    (j['item_id'],j['job_sha256'],self.amendment_sha,j['request_kind']))
                db.execute("INSERT OR IGNORE INTO jobs(key,item_id,status) VALUES(?,?,'pending')",(j['job_sha256'],j['item_id']))
            # Only requests that never reached countTokens can be locally resumed.
            for key in self.keys:
                db.execute("UPDATE jobs SET status='pending' WHERE key=? AND status='claimed' AND counts=0 AND attempts=0",(key,))

    def claim(self,key):
        if key not in self.keys:raise StopRun('outside_expanded_list')
        return super().claim(key)

    def status(self,key):
        with self.db() as db:return db.execute('SELECT status FROM jobs WHERE key=?',(key,)).fetchone()[0]

    def stats(self):
        result=super().stats()
        with self.db() as db:
            rows=db.execute('SELECT j.status,j.attempts,j.actual,j.reservation FROM jobs j JOIN expanded_requests e ON e.key=j.key').fetchall()
        result['expanded']={'products':len(rows),'generation_attempts':sum(r[1] for r in rows),
            'known_actual_usd':sum(r[2] or 0 for r in rows),
            'unknown_reserved_usd':sum(r[3] for r in rows if r[2] is None),
            'statuses':{s:sum(r[0]==s for r in rows) for s in sorted({r[0] for r in rows})}}
        return result
