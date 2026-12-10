"""A new one-attempt/product segment inside the unreset cumulative ledger."""
import json
from common.style_artifact import digest
from tools.catalog_final.checkpoint import Ledger,StopRun

ADDITIONAL_CAP=961
GENERATION_CAP=2210
TOTAL_COST_CAP=6
BASELINE_ATTEMPTS=1249
COST_EPSILON=1e-9


class RecoveryLedger(Ledger):
    def __init__(self,path,plan,amendment,jobs):
        super().__init__(path,plan,digest(plan));self.limits=amendment['limits'];self.keys={j['job_sha256'] for j in jobs}
        if (not amendment.get('approved') or len(jobs)>ADDITIONAL_CAP or len({j['item_id'] for j in jobs})!=len(jobs)
            or self.limits['max_generation_attempts']!=GENERATION_CAP or self.limits['max_usd']!=TOTAL_COST_CAP):raise StopRun('invalid_recovery_approval')
        with self.db(True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS recovery_requests (item_id TEXT PRIMARY KEY,key TEXT UNIQUE NOT NULL,amendment_sha256 TEXT NOT NULL)')
            prior=db.execute('SELECT sha256 FROM scope_amendments WHERE version=?',(amendment['version'],)).fetchone()
            if prior and prior[0]!=digest(amendment):raise StopRun('recovery_amendment_changed')
            if not prior:
                n,cost=db.execute('SELECT SUM(attempts),SUM(COALESCE(actual,reservation)) FROM jobs').fetchone()
                if n!=BASELINE_ATTEMPTS or abs(cost-amendment['prior_known_usd']-amendment['prior_unknown_reserved_usd'])>COST_EPSILON:raise StopRun('recovery_baseline_changed')
                db.execute('INSERT INTO scope_amendments VALUES(?,?,?)',(amendment['version'],digest(amendment),json.dumps(amendment)))
            for j in jobs:
                prev=db.execute('SELECT key,amendment_sha256 FROM recovery_requests WHERE item_id=?',(j['item_id'],)).fetchone()
                if prev and prev!=(j['job_sha256'],digest(amendment)):raise StopRun('recovery_duplicate_product')
                db.execute('INSERT OR IGNORE INTO recovery_requests VALUES(?,?,?)',(j['item_id'],j['job_sha256'],digest(amendment)))
                db.execute("INSERT OR IGNORE INTO jobs(key,item_id,status) VALUES(?,?,'pending')",(j['job_sha256'],j['item_id']))
    def claim(self,key):
        if key not in self.keys:raise StopRun('outside_recovery_list')
        return super().claim(key)
    def status(self,key):
        with self.db() as db:return db.execute('SELECT status FROM jobs WHERE key=?',(key,)).fetchone()[0]
    def stats(self):
        result=super().stats()
        with self.db() as db:rows=db.execute('SELECT j.status,j.attempts,j.actual,j.reservation FROM jobs j JOIN recovery_requests r ON j.key=r.key').fetchall()
        result['expanded']={'products':len(rows),'generation_attempts':sum(r[1] for r in rows),
            'known_actual_usd':sum(r[2] or 0 for r in rows),'unknown_reserved_usd':sum(r[3] for r in rows if r[2] is None),
            'statuses':{s:sum(r[0]==s for r in rows) for s in {r[0] for r in rows}}}
        return result
