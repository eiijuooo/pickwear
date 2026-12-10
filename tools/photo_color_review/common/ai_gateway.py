"""Bounded, explicitly approved photo experiment; never imports customer runtime state."""
import hashlib
import json
from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from time import perf_counter

import httpx
from common.ai_gateway import configuration, key_status
from tools.style_integration.common.ai_gateway import API

GENERATION_LIMIT = 5
EMBEDDING_LIMIT = 6
USD_CAP = .10
INPUT_PRICE = .25 / 1_000_000
OUTPUT_PRICE = 1.50 / 1_000_000
EMBEDDING_PRICE = .45 / 1_000_000
RESERVED_INPUT = 40000
MAX_OUTPUT = 2048
EMBEDDING_TOKEN_LIMIT = 8192
TIMEOUT_SECONDS = 40
DIMENSIONS = 768
GEN_RESERVE = RESERVED_INPUT * INPUT_PRICE + MAX_OUTPUT * OUTPUT_PRICE
EMBED_RESERVE = EMBEDDING_TOKEN_LIMIT * EMBEDDING_PRICE
LIMITS = {'generate': GENERATION_LIMIT, 'embed_image': EMBEDDING_LIMIT}
MODELS = {'generate': 'gemini-3.1-flash-lite', 'embed_image': 'gemini-embedding-2'}


class ExperimentStopped(RuntimeError):
    pass


class Gateway:
    def __init__(self, out):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.config = configuration()
        self.secret = self.config.get('LLM_API_KEY', '')
        if key_status(self.secret) != 'present':
            raise ExperimentStopped('key_unavailable')
        self.client = httpx.Client(timeout=TIMEOUT_SECONDS, trust_env=False,
            transport=httpx.HTTPTransport(retries=0), headers={'x-goog-api-key': self.secret})
        self.db = sqlite3.connect(self.out/'experiment-ledger.sqlite')
        self.db.execute('CREATE TABLE IF NOT EXISTS jobs (job TEXT PRIMARY KEY, kind TEXT, status TEXT, '
                        'reservation REAL, actual REAL, input_sha TEXT, receipt TEXT)')
        self.db.commit()

    def stats(self):
        rows = self.db.execute('SELECT kind,status,reservation,actual FROM jobs').fetchall()
        return {'attempts': {kind: sum(r[0] == kind for r in rows) for kind in LIMITS},
                'known_usd': sum(r[3] for r in rows if r[3] is not None),
                'unknown_or_inflight_usd': sum(r[2] for r in rows if r[3] is None),
                'cap_usd': USD_CAP}

    def reserve(self, job, kind, payload):
        fingerprint = hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        self.db.execute('BEGIN IMMEDIATE')
        previous = self.db.execute('SELECT input_sha FROM jobs WHERE job=?',(job,)).fetchone()
        if previous:
            self.db.rollback()
            if previous[0] != fingerprint: raise ExperimentStopped('attempt_input_changed')
            return False
        stats = self.stats()
        reserved = GEN_RESERVE if kind == 'generate' else EMBED_RESERVE
        if (stats['attempts'][kind] >= LIMITS[kind] or
                stats['known_usd'] + stats['unknown_or_inflight_usd'] + reserved > USD_CAP):
            self.db.rollback(); raise ExperimentStopped('approved_limit_reached')
        self.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?)',
            (job,kind,'attempt_started',reserved,None,fingerprint,None))
        self.db.commit()
        return True

    def run(self, job, kind, model, payload):
        if model != MODELS.get(kind):
            raise ExperimentStopped('model_outside_approved_experiment')
        if not self.reserve(job,kind,payload):
            return {'job':job,'status':'already_attempted','new_calls':0}
        started = perf_counter()
        record = {'job':job,'kind':kind,'model':model,'provider_attempts':1,
                  'started_utc':datetime.now(timezone.utc).isoformat(),
                  'retries':0,'input_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}
        actual = None
        try:
            method = 'generateContent' if kind == 'generate' else 'embedContent'
            reply = self.client.post(API+'/models/'+model+':'+method,json=payload)
            try:body = reply.json()
            except ValueError:body = {'invalid_json':True,'raw_text':reply.text}
            record.update(http_status=reply.status_code,raw=body,
                          retry_after=reply.headers.get('Retry-After'))
            if reply.status_code == 200:
                usage = body.get('usageMetadata', {})
                record['usage'] = usage
                if kind == 'generate' and isinstance(usage.get('promptTokenCount'),int):
                    output = usage.get('candidatesTokenCount')
                    if isinstance(output,int):
                        actual = usage['promptTokenCount'] * INPUT_PRICE + (output + usage.get('thoughtsTokenCount',0)) * OUTPUT_PRICE
                elif kind == 'embed_image':
                    count = usage.get('promptTokenCount') or usage.get('totalTokenCount')
                    if isinstance(count,int):actual = count * EMBEDDING_PRICE
                record['status'] = 'received_unvalidated'
            else:record['status'] = 'provider_error'
        except httpx.HTTPError as error:
            record.update(status='transport_error',error_type=type(error).__name__)
        record.update(elapsed_ms=(perf_counter()-started)*1000,known_usd=actual)
        # Original response/usage is persisted before any contract validation.
        safe = json.dumps(record,ensure_ascii=False,indent=2).replace(self.secret,'[REDACTED]')
        path = self.out/(job+'.json');path.write_text(safe)
        self.db.execute('UPDATE jobs SET status=?,actual=?,receipt=? WHERE job=?',
                        (record['status'],actual,path.name,job));self.db.commit()
        if record.get('http_status') == 429:raise ExperimentStopped('provider_quota_stop_no_retry')
        reservation = GEN_RESERVE if kind == 'generate' else EMBED_RESERVE
        if actual is not None and actual > reservation:
            raise ExperimentStopped('reported_usage_exceeds_per_request_reservation')
        stats = self.stats()
        if stats['known_usd']+stats['unknown_or_inflight_usd'] > USD_CAP:
            raise ExperimentStopped('reported_cost_above_guard')
        return {k:v for k,v in record.items() if k!='raw'}

    def close(self):
        self.client.close();self.db.close()
