"""Persistent isolated counter adapter. Does not claim to execute Redis Lua."""
import json
import sqlite3
from common.ai_limits import RESERVE_LUA
from common.redis_state import StateUnavailable


class CounterStore:
    def __init__(self, path):
        self.path = str(path)
        self.down = False
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS counters (key TEXT PRIMARY KEY, value TEXT)')

    def connect(self):
        if self.down:
            raise StateUnavailable('isolated outage')
        return sqlite3.connect(self.path, timeout=5)

    def get(self, key):
        with self.connect() as db:
            row = db.execute('SELECT value FROM counters WHERE key=?', (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def set(self, key, value, ttl):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO counters VALUES (?,?)', (key, json.dumps(value)))

    def increment(self, key):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM counters WHERE key=?', (key,)).fetchone()
            value = int(row[0]) + 1 if row else 1
            db.execute('INSERT OR REPLACE INTO counters VALUES (?,?)', (key, str(value)))

    def eval(self, script, keys, args):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            values = []
            for key in keys:
                row = db.execute('SELECT value FROM counters WHERE key=?', (key,)).fetchone()
                values.append(int(row[0]) if row else 0)
            if not args:
                for key, value in zip(keys, values):
                    db.execute('UPDATE counters SET value=? WHERE key=?', (str(max(0, value-1)), key))
                return 1
            if script != RESERVE_LUA:
                raise StateUnavailable('unsupported test script')
            request, daily, _, run_limit, run, member, service, photo, exempt = args
            blockers = []
            for index, limit, scope in ((0, request, 1), (1, daily, 2)):
                if values[index] >= limit:
                    blockers.append(scope)
            if run and values[3] >= run_limit:
                blockers.append(3)
            if photo:
                if not exempt and values[3+run] >= member:
                    blockers.append(4)
                if values[4+run] >= service:
                    blockers.append(5)
            if blockers:
                return [0, *blockers]
            for key, value in zip(keys, values):
                db.execute('INSERT OR REPLACE INTO counters VALUES (?,?)', (key, str(value+1)))
            return [1]
