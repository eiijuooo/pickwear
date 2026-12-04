"""Durable accounts, revocable sessions and account-owned snapshots.

Separate from legacy UUID/Redis profiles. One gateway replica uses its existing
volume; callers must not put this file under a catalog or ephemeral directory.
"""
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from uuid import uuid4

DB_VERSION = 1
BUSY_SECONDS = 2
SESSION_SECONDS = 7 * 24 * 60 * 60
IDLE_SECONDS = 24 * 60 * 60
RATE_SECONDS = 15 * 60
LOGIN_USER_LIMIT = 8
LOGIN_CLIENT_LIMIT = 40
REGISTER_CLIENT_LIMIT = 8
LOGIN_NETWORK_LIMIT = 240
REGISTER_NETWORK_LIMIT = 120
MAX_SAVED = 200
MAX_MEMBER_EVENTS = 200
SCRYPT_N, SCRYPT_R, SCRYPT_P = 32768, 8, 3
SCRYPT_MEMORY = 64 * 1024 * 1024
HASH_SLOTS = threading.BoundedSemaphore(2)
USERNAME = re.compile(r'[a-z0-9][a-z0-9._-]{2,31}\Z')


class MemberError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def password_hash(password, salt):
    if not HASH_SLOTS.acquire(blocking=False):
        raise MemberError(503, 'account_busy')
    try:
        return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=SCRYPT_N,
                              r=SCRYPT_R, p=SCRYPT_P, maxmem=SCRYPT_MEMORY).hex()
    finally:
        HASH_SLOTS.release()


class MemberStore:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = Path(path), clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, DB_VERSION):
                raise RuntimeError('unsupported_member_schema')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS members (
                    id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL, created REAL NOT NULL,
                    preferences TEXT, version INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, member_id TEXT NOT NULL REFERENCES members(id),
                    csrf TEXT NOT NULL, expires REAL NOT NULL, touched REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts (
                    key TEXT PRIMARY KEY, started REAL NOT NULL, count INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS closets (
                    id TEXT PRIMARY KEY, member_id TEXT NOT NULL REFERENCES members(id),
                    idem TEXT NOT NULL, payload_hash TEXT NOT NULL, name TEXT NOT NULL,
                    snapshot TEXT NOT NULL, created REAL NOT NULL, deleted INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(member_id, idem));
                CREATE INDEX IF NOT EXISTS closet_owner ON closets(member_id, created);
                CREATE TABLE IF NOT EXISTS wishlist (
                    member_id TEXT NOT NULL REFERENCES members(id), item_id TEXT NOT NULL,
                    snapshot TEXT NOT NULL, created REAL NOT NULL,
                    PRIMARY KEY(member_id, item_id));
                CREATE TABLE IF NOT EXISTS member_events (
                    member_id TEXT NOT NULL REFERENCES members(id), token TEXT NOT NULL,
                    kind TEXT NOT NULL, items TEXT NOT NULL, created REAL NOT NULL,
                    PRIMARY KEY(member_id, token));
            ''')
            db.execute(f'PRAGMA user_version={DB_VERSION}')
        if os.name != 'nt':
            self.path.parent.chmod(0o700)
            self.path.chmod(0o600)

    @contextmanager
    def db(self, write=False):
        try:
            db = sqlite3.connect(self.path, timeout=BUSY_SECONDS)
        except sqlite3.Error:
            raise MemberError(503, 'account_storage_unavailable') from None
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA synchronous=FULL')
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except sqlite3.Error:
            db.rollback()
            raise MemberError(503, 'account_storage_unavailable') from None
        finally:
            db.close()

    def rate(self, keys):
        now = self.clock()
        with self.db(True) as db:
            db.execute('DELETE FROM attempts WHERE started < ?', (now - RATE_SECONDS,))
            for key, limit in keys:
                row = db.execute('SELECT count FROM attempts WHERE key=?', (key,)).fetchone()
                if row and row['count'] >= limit:
                    raise MemberError(429, 'account_rate_limited')
            for key, _ in keys:
                db.execute('INSERT INTO attempts VALUES(?,?,1) ON CONFLICT(key) DO UPDATE SET count=count+1', (key, now))

    def authenticate(self, username, password, ip, register=False, client=None):
        username = username.strip().lower()
        if not USERNAME.fullmatch(username) or not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise MemberError(422, 'invalid_credentials_format')
        # Never store raw IP or entered credentials in diagnostics/rate keys.
        action = 'register' if register else 'login'
        self.rate([(action + ':network:' + digest(ip), REGISTER_NETWORK_LIMIT if register else LOGIN_NETWORK_LIMIT),
                   (action + ':client:' + digest(client or ip), REGISTER_CLIENT_LIMIT if register else LOGIN_CLIENT_LIMIT),
                   (action + ':user:' + digest(username), LOGIN_USER_LIMIT)])
        with self.db() as db:
            member = db.execute('SELECT * FROM members WHERE username=?', (username,)).fetchone()
        salt = secrets.token_hex(16) if register or not member else member['salt']
        hashed = password_hash(password, salt)
        if register:
            if member:
                raise MemberError(409, 'username_unavailable')
            member_id = str(uuid4())
            with self.db(True) as db:
                if db.execute('SELECT 1 FROM members WHERE username=?', (username,)).fetchone():
                    raise MemberError(409, 'username_unavailable')
                db.execute('INSERT INTO members(id,username,salt,password_hash,created) VALUES(?,?,?,?,?)',
                           (member_id, username, salt, hashed, self.clock()))
        else:
            if not member or not hmac.compare_digest(hashed, member['password_hash']):
                raise MemberError(401, 'invalid_credentials')
            member_id = member['id']
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        now = self.clock()
        with self.db(True) as db:
            db.execute('DELETE FROM sessions WHERE expires<=? OR touched<=?', (now, now-IDLE_SECONDS))
            db.execute('INSERT INTO sessions VALUES(?,?,?,?,?)', (digest(token), member_id, csrf, now+SESSION_SECONDS, now))
        return token, {'id': member_id, 'username': username, 'csrf': csrf, 'expires_at': now+SESSION_SECONDS}

    def session(self, token):
        if not token or len(token) > 128:
            return None
        now = self.clock()
        with self.db(True) as db:
            row = db.execute('''SELECT s.*, m.username FROM sessions s JOIN members m ON m.id=s.member_id
                                WHERE token_hash=?''', (digest(token),)).fetchone()
            if not row or row['expires'] <= now or row['touched'] <= now-IDLE_SECONDS:
                return None
            db.execute('UPDATE sessions SET touched=? WHERE token_hash=?', (now, digest(token)))
        return {'id': row['member_id'], 'username': row['username'], 'csrf': row['csrf'], 'expires_at': row['expires']}

    def logout(self, token):
        with self.db(True) as db:
            db.execute('DELETE FROM sessions WHERE token_hash=?', (digest(token or ''),))

    def exists(self, user):
        with self.db() as db:
            return db.execute('SELECT 1 FROM members WHERE id=?', (user,)).fetchone() is not None

    def event(self, user, token, kind, items):
        with self.db(True) as db:
            result=db.execute('INSERT OR IGNORE INTO member_events VALUES(?,?,?,?,?)',
                              (user,token,kind,canonical(items),self.clock()))
            stored=result.rowcount>0
            db.execute('''DELETE FROM member_events WHERE member_id=? AND token NOT IN
                (SELECT token FROM member_events WHERE member_id=? ORDER BY created DESC,rowid DESC LIMIT ?)''',
                (user,user,MAX_MEMBER_EVENTS))
            return stored

    def profile(self, user):
        with self.db() as db:
            row = db.execute('SELECT preferences,version FROM members WHERE id=?', (user,)).fetchone()
        if not row:
            raise MemberError(401, 'session_expired')
        return (json.loads(row['preferences']) if row['preferences'] else None), row['version']

    def save_profile(self, user, prefs, expected):
        encoded = canonical(prefs)
        with self.db(True) as db:
            row = db.execute('SELECT preferences,version FROM members WHERE id=?', (user,)).fetchone()
            if not row:
                raise MemberError(401, 'session_expired')
            if row['preferences'] == encoded:
                return 0, row['version']
            if row['version'] != expected:
                return -1, row['version']
            db.execute('UPDATE members SET preferences=?,version=version+1 WHERE id=?', (encoded, user))
            return 1, row['version'] + 1

    @staticmethod
    def record(row):
        return {'id': row['id'], 'name': row['name'], 'saved_at': row['created'], 'snapshot': json.loads(row['snapshot'])}

    def retry(self, user, idem, payload_hash):
        with self.db() as db:
            row = db.execute('SELECT * FROM closets WHERE member_id=? AND idem=?', (user, idem)).fetchone()
        if not row:
            return None
        if row['payload_hash'] != payload_hash:
            raise MemberError(409, 'save_key_conflict')
        if row['deleted']:
            raise MemberError(409, 'saved_outfit_deleted')
        return self.record(row)

    def save(self, user, idem, payload_hash, name, snapshot):
        with self.db(True) as db:
            row = db.execute('SELECT * FROM closets WHERE member_id=? AND idem=?', (user, idem)).fetchone()
            if row:
                if row['payload_hash'] != payload_hash or row['deleted']:
                    raise MemberError(409, 'save_key_conflict')
                return self.record(row)
            count = db.execute('SELECT count(*) FROM closets WHERE member_id=? AND deleted=0', (user,)).fetchone()[0]
            if count >= MAX_SAVED:
                raise MemberError(409, 'closet_full')
            key = str(uuid4())
            db.execute('INSERT INTO closets VALUES(?,?,?,?,?,?,?,0)',
                       (key, user, idem, payload_hash, name, canonical(snapshot), self.clock()))
            return self.record(db.execute('SELECT * FROM closets WHERE id=?', (key,)).fetchone())

    def list(self, user):
        with self.db() as db:
            return [self.record(row) for row in db.execute(
                'SELECT * FROM closets WHERE member_id=? AND deleted=0 ORDER BY created DESC,id DESC', (user,))]

    def get(self, user, key):
        with self.db() as db:
            row = db.execute('SELECT * FROM closets WHERE member_id=? AND id=? AND deleted=0', (user, key)).fetchone()
        if not row:
            raise MemberError(404, 'saved_outfit_not_found')
        return self.record(row)

    def delete(self, user, key):
        with self.db(True) as db:
            row = db.execute('SELECT id FROM closets WHERE member_id=? AND id=?', (user, key)).fetchone()
            if not row:
                raise MemberError(404, 'saved_outfit_not_found')
            # Keep only the deduplication tombstone, not the deleted outfit data.
            db.execute("UPDATE closets SET deleted=1,snapshot='{}',name='' WHERE id=? AND member_id=?", (key, user))
