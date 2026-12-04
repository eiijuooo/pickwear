"""Isolated, user-authorized image labeling call site. No production imports/writes.

This separate common/ai_gateway owns all experiment HTTP calls, limits and audit.
It is never imported by the customer services or counted as a search A4 success.
"""
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
import time

import httpx
from dotenv import dotenv_values
from ..paths import ROOT, OUT, save

MODEL='gemini-3.1-flash-lite'
API='https://generativelanguage.googleapis.com/v1beta'
MAX_GENERATIONS=12
MAX_RETRIES=2
USD_CAP=0.5
INPUT_USD_MILLION=.25
OUTPUT_USD_MILLION=1.5
MAX_COUNTED_INPUT=26000
RESERVED_INPUT=40000
MAX_OUTPUT=4096
RESERVED_USD=(RESERVED_INPUT*INPUT_USD_MILLION+MAX_OUTPUT*OUTPUT_USD_MILLION)/1_000_000
GEN_TIMEOUT=45
MIN_INTERVAL=5
LEDGER=OUT/'experiment-ledger.sqlite'


def now():
    return datetime.now(timezone.utc).isoformat()


class ExperimentStopped(RuntimeError):
    pass


def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate_json_key:'+key)
        result[key]=value
    return result


class Gateway:
    def __init__(self, output=OUT, max_generations=MAX_GENERATIONS, max_retries=MAX_RETRIES):
        self.output = output
        self.max_generations = max_generations
        self.max_retries = max_retries
        self.output.mkdir(parents=True, exist_ok=True)
        cfg=dotenv_values(ROOT/'.env',interpolate=False)
        self.secret=cfg.get('LLM_API_KEY') or ''
        if not self.secret:raise ExperimentStopped('experiment_key_missing')
        if cfg.get('GENERATION_MODEL') != MODEL:raise ExperimentStopped('review_model_changed')
        self.client=httpx.Client(timeout=GEN_TIMEOUT,trust_env=False,headers={'x-goog-api-key':self.secret})
        self.db=sqlite3.connect(self.output/'experiment-ledger.sqlite')
        self.db.execute('CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY, job TEXT, kind TEXT, started TEXT, status TEXT, reserved REAL, actual REAL, payload_sha TEXT, meta TEXT)')
        self.db.commit()

    def safe_error(self,response):
        try:error=response.json().get('error',{})
        except ValueError:error={}
        message=str(error.get('message','provider_error')).replace(self.secret,'[REDACTED]')
        message=re.sub(r'AIza[\w-]+','[REDACTED]',message)
        return {'http_status':response.status_code,'code':error.get('code'),'status':error.get('status'),'message':message[:1800]}

    def preflight(self):
        response=self.client.get(API+'/models/'+MODEL)
        if response.status_code!=200:
            result={'available':False,'error':self.safe_error(response)}
        else:
            data=response.json()
            result={'available':True,'model':data.get('name'),'version':data.get('version'),
                    'methods':data.get('supportedGenerationMethods'),'input_limit':data.get('inputTokenLimit'),
                    'output_limit':data.get('outputTokenLimit')}
        result.update(checked_at=now(),key_source='existing local .env / LLM_API_KEY (value withheld)',
                      provider_remaining_quota='not exposed by model metadata; AI Studio account console not queried',
                      experiment_max_generations=self.max_generations,experiment_max_retries=self.max_retries,
                      experiment_usd_cap=USD_CAP,input_price=INPUT_USD_MILLION,output_price=OUTPUT_USD_MILLION,
                      prices_per_million=True,pricing_url='https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite',
                      automatic_retries=0,production_ledger='unchanged; separate experiment ledger')
        save(self.output/'provider-preflight.json',result)
        return result

    def stats(self):
        rows=self.db.execute('SELECT kind,status,reserved,actual FROM calls').fetchall()
        return {'generation_attempts':sum(r[0] in ('generate','retry') for r in rows),
                'retry_attempts':sum(r[0]=='retry' for r in rows),
                'count_token_requests':sum(r[0]=='count' for r in rows),
                'reserved_usd':sum(r[2] or 0 for r in rows),
                'known_actual_usd':sum(r[3] or 0 for r in rows),
                'unknown_generation_usage':sum(r[0] in ('generate','retry') and r[3] is None for r in rows)}

    def record(self,job,kind,payload_sha,reserved=0):
        self.db.execute('BEGIN IMMEDIATE')
        stats=self.stats()
        if kind in ('generate','retry'):
            if stats['generation_attempts']>=self.max_generations or stats['reserved_usd']+reserved>USD_CAP:
                self.db.rollback();raise ExperimentStopped('experiment_limit')
            if kind=='retry' and stats['retry_attempts']>=self.max_retries:
                self.db.rollback();raise ExperimentStopped('retry_limit')
        if kind=='count' and stats['count_token_requests']>=self.max_generations:
            self.db.rollback();raise ExperimentStopped('metadata_request_limit')
        cur=self.db.execute('INSERT INTO calls(job,kind,started,status,reserved,payload_sha) VALUES(?,?,?,?,?,?)',
                            (job,kind,now(),'attempt_started',reserved,payload_sha))
        self.db.commit();return cur.lastrowid

    def finish(self,call_id,status,meta,actual=None):
        self.db.execute('UPDATE calls SET status=?,actual=?,meta=? WHERE id=?',(status,actual,json.dumps(meta),call_id));self.db.commit()

    def generate(self,job,parts,schema,retry=False):
        payload={'contents':[{'role':'user','parts':parts}],
                 'generationConfig':{'responseMimeType':'application/json','responseJsonSchema':schema,
                   'thinkingConfig':{'thinkingLevel':'MINIMAL'},'temperature':0,'maxOutputTokens':MAX_OUTPUT}}
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        record={'job':job,'input_sha256':digest,'model':MODEL,'started_at':now(),'provider_calls':0,'embedding_calls':0}
        call_id=self.record(job,'count',digest)
        try:
            counted=self.client.post(API+'/models/'+MODEL+':countTokens',json={'contents':payload['contents']})
        except httpx.HTTPError as e:
            self.finish(call_id,'transport',{'type':type(e).__name__});return {**record,'status':'preflight_failed','error':{'type':type(e).__name__}}
        if counted.status_code!=200:
            error=self.safe_error(counted);self.finish(call_id,'error',error)
            return {**record,'status':'preflight_failed','error':error}
        count=counted.json()['totalTokens'];self.finish(call_id,'ok',{'input_tokens':count},0)
        if count>MAX_COUNTED_INPUT:return {**record,'status':'input_limit','input_tokens':count}
        reserved_input=count+len(json.dumps(schema,ensure_ascii=False))+1024
        reservation=(reserved_input*INPUT_USD_MILLION+MAX_OUTPUT*OUTPUT_USD_MILLION)/1_000_000
        call_id=self.record(job,'retry' if retry else 'generate',digest,reservation)
        record.update(provider_calls=1,counted_input_tokens=count,max_output_tokens=MAX_OUTPUT,ledger_call_id=call_id,reserved_input_tokens=reserved_input,reserved_usd=reservation)
        start=time.perf_counter()
        try:
            response=self.client.post(API+'/models/'+MODEL+':generateContent',json=payload)
            record['elapsed_ms']=(time.perf_counter()-start)*1000
            if response.status_code!=200:
                error=self.safe_error(response);self.finish(call_id,'error',error)
                record.update(status='provider_error',error=error,finished_at=now())
                save(self.output/'provider-receipts'/(str(call_id)+'.json'),record)
                return record
            body=response.json();usage=body.get('usageMetadata',{})
            actual=(usage.get('promptTokenCount',0)*INPUT_USD_MILLION+(usage.get('candidatesTokenCount',0)+usage.get('thoughtsTokenCount',0))*OUTPUT_USD_MILLION)/1_000_000
            parts=body.get('candidates',[{}])[0].get('content',{}).get('parts',[])
            text=''.join(p.get('text','') for p in parts if not p.get('thought'))
            record.update(usage=usage,actual_usd=actual,response_model=body.get('modelVersion'),response_id=body.get('responseId'),
                          finish_reason=body.get('candidates',[{}])[0].get('finishReason'),finished_at=now())
            # Persist the exact output and tokens before parsing/validation can fail.
            record.update(status='received_unvalidated',raw_output=text)
            save(self.output/'provider-receipts'/(str(call_id)+'.json'),record)
            self.finish(call_id,'received_unvalidated',{k:v for k,v in record.items() if k!='raw_output'},actual)
            try:value=json.loads(text,object_pairs_hook=unique_object)
            except ValueError:
                record.update(status='invalid_json',raw_output=text)
            else:record.update(status='ok',value=value)
            save(self.output/'provider-receipts'/(str(call_id)+'.json'),record)
            self.finish(call_id,record['status'],{k:v for k,v in record.items() if k not in ('value','raw_output')},actual)
            if usage.get('promptTokenCount',0)>reserved_input:
                record['cost_guard_issue']='reported_input_exceeds_reservation';raise ExperimentStopped('input_cost_guard')
            return record
        except httpx.HTTPError as e:
            record.update(status='transport_error',error={'type':type(e).__name__},elapsed_ms=(time.perf_counter()-start)*1000,finished_at=now())
            save(self.output/'provider-receipts'/(str(call_id)+'.json'),record)
            self.finish(call_id,'transport_error',record);return record

    def close(self):
        self.client.close();self.db.close()
