"""Durable, bounded ledger for a separately approved complete labeling run."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import threading
import time

WINDOW_SECONDS=60
WAIT_SLICE_SECONDS=1
DB_TIMEOUT=15


class StopRun(RuntimeError):pass


class Ledger:
    def __init__(self,path,plan,plan_hash):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.limits=plan['limits']
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (key TEXT PRIMARY KEY,item_id TEXT NOT NULL,
                status TEXT NOT NULL,counts INTEGER NOT NULL DEFAULT 0,attempts INTEGER NOT NULL DEFAULT 0,
                reservation REAL NOT NULL DEFAULT 0,actual REAL,details TEXT);''')
            old=db.execute("SELECT value FROM meta WHERE key='plan_sha256'").fetchone()
            if old and old[0]!=plan_hash:raise StopRun('plan_changed_do_not_reset_ledger')
            db.execute("INSERT OR IGNORE INTO meta VALUES('plan_sha256',?)",(plan_hash,))
            db.execute("INSERT OR IGNORE INTO meta VALUES('prior_history',?)",(json.dumps(plan['history']),))

    @contextmanager
    def db(self,write=False):
        db=sqlite3.connect(self.path,timeout=DB_TIMEOUT)
        try:
            if write:db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()

    def initialize(self,jobs):
        with self.db(True) as db:
            db.executemany('INSERT OR IGNORE INTO jobs(key,item_id,status) VALUES(?,?,?)',
                [(r['job_sha256'],r['item_id'],'pending') for r in jobs])
            # No provider request was reserved in these crashed local preparations.
            db.execute("UPDATE jobs SET status='pending' WHERE status='claimed' AND counts=0 AND attempts=0")
            db.execute("UPDATE jobs SET status='counted' WHERE status='claimed_counted' AND attempts=0")

    def claim(self,key):
        with self.db(True) as db:
            changed=db.execute("UPDATE jobs SET status='claimed' WHERE key=? AND status='pending'",(key,)).rowcount
            if not changed:
                changed=db.execute("UPDATE jobs SET status='claimed_counted' WHERE key=? AND status='counted' AND attempts=0",(key,)).rowcount
            return changed==1

    def prior_count(self,key):
        with self.db() as db:
            row=db.execute("SELECT details FROM jobs WHERE key=? AND status='claimed_counted'",(key,)).fetchone()
        return json.loads(row[0])['input_tokens'] if row else None

    def reserve_count(self,key):
        with self.db(True) as db:
            count=db.execute('SELECT COALESCE(SUM(counts),0) FROM jobs').fetchone()[0]
            row=db.execute('SELECT counts,status FROM jobs WHERE key=?',(key,)).fetchone()
            if count>=self.limits['max_count_token_requests'] or row!=(0,'claimed'):
                raise StopRun('count_cap_or_duplicate')
            db.execute("UPDATE jobs SET counts=1,status='count_started' WHERE key=?",(key,))

    def reserve_generation(self,key,reserved):
        if reserved<=0:raise StopRun('invalid_reservation')
        with self.db(True) as db:
            attempts,cost=db.execute('SELECT COALESCE(SUM(attempts),0),COALESCE(SUM(COALESCE(actual,reservation)),0) FROM jobs').fetchone()
            row=db.execute('SELECT attempts,status FROM jobs WHERE key=?',(key,)).fetchone()
            if row not in ((0,'count_started'),(0,'counted'),(0,'claimed_counted')):raise StopRun('generation_duplicate_or_unprepared')
            if attempts>=self.limits['max_generation_attempts'] or cost+reserved>self.limits['max_usd']:
                raise StopRun('approved_call_or_cost_cap')
            db.execute("UPDATE jobs SET attempts=1,reservation=?,status='generation_started' WHERE key=?",(reserved,key))

    def counted(self,key,tokens):
        self.finish_job(key,'counted',{'input_tokens':tokens})

    def finish_generation(self,key,status,actual):
        if actual is not None and actual<0:raise StopRun('invalid_usage')
        with self.db(True) as db:
            db.execute('UPDATE jobs SET status=?,actual=? WHERE key=?',(status,actual,key))

    def finish_job(self,key,status,details=None):
        with self.db(True) as db:
            db.execute('UPDATE jobs SET status=?,details=? WHERE key=?',(status,json.dumps(details),key))

    def stats(self):
        with self.db() as db:
            rows=db.execute('SELECT status,counts,attempts,reservation,actual FROM jobs').fetchall()
        return {'jobs':len(rows),'status':{s:sum(r[0]==s for r in rows) for s in sorted({r[0] for r in rows})},
            'count_requests':sum(r[1] for r in rows),'generation_attempts':sum(r[2] for r in rows),
            'known_actual_usd':sum(r[4] or 0 for r in rows),
            'unknown_or_inflight_reserved_usd':sum(r[3] for r in rows if r[4] is None),
            'cost_guard_usd':sum(r[3] if r[4] is None else r[4] for r in rows),
            'embeddings':0,'automatic_retries':0}


class RateLimiter:
    def __init__(self,rpm,tpm,clock=time.monotonic):
        self.rpm,self.tpm,self.clock=rpm,tpm,clock
        self.events=[];self.lock=threading.Lock()

    def wait(self,tokens,stop):
        if tokens>self.tpm:raise StopRun('single_input_exceeds_tpm')
        while not stop.is_set():
            with self.lock:
                now=self.clock();self.events=[r for r in self.events if now-r[0]<WINDOW_SECONDS]
                if len(self.events)<self.rpm and sum(r[1] for r in self.events)+tokens<=self.tpm:
                    self.events.append((now,tokens));return True
            stop.wait(WAIT_SLICE_SECONDS)
        return False
