"""Explicitly approved offline labeling only; free model metadata has its own CLI."""
import base64
import hashlib
import json
from datetime import datetime, timezone
import time
from contextlib import nullcontext
import httpx
from dotenv import dotenv_values
from tools.catalog_final.paths import ROOT, OUT, save
from tools.style_integration.common.ai_gateway import unique_object
from tools.style_integration.observation import schema, prompt

MODEL='gemini-3.1-flash-lite'
API='https://generativelanguage.googleapis.com/v1beta/models/'
INPUT_PRICE,OUTPUT_PRICE=.25,1.5
MAX_OUTPUT,MAX_COUNTED_INPUT,SCHEMA_MARGIN=4096,26000,1024
TIMEOUT=45


def client():
    settings=dotenv_values(ROOT/'.env',interpolate=False)
    if settings.get('GENERATION_MODEL')!=MODEL:raise RuntimeError('configured_model_changed')
    key=settings.get('LLM_API_KEY')
    if not key:raise RuntimeError('existing_key_unavailable')
    return httpx.Client(headers={'x-goog-api-key':key},timeout=TIMEOUT,trust_env=False,
        transport=httpx.HTTPTransport(retries=0))


def metadata(destination=None):
    with client() as c:
        response=c.get(API+MODEL)
        if response.status_code!=200:raise RuntimeError('model_metadata_http_'+str(response.status_code))
        value=response.json()
    result={k:value.get(k) for k in ('name','version','inputTokenLimit','outputTokenLimit','supportedGenerationMethods')}
    result.update(checked_at=datetime.now(timezone.utc).isoformat(),generation_attempts=0,
        embeddings=0,request='GET model metadata only',quota_verified=False)
    save(destination or OUT/'provider-metadata.json',result)
    return result


def generate(job,image,mime,ledger,limiter,stop,*,observation=None,folder=None,provider_client=None,halt_on_individual_failure=True):
    """Persist raw body before parse/checks; never retry an ambiguous response."""
    key=job['job_sha256'];definition=observation.schema() if observation else schema()
    text=observation.prompt(job['target_hint']) if observation else prompt(job['category_l1'])
    # An ungenerated item may already have an exact prior countTokens response.
    # The immutable queue then carries that original prompt, avoiding a recount.
    text=job.get('request_prompt',text)
    folder=folder or OUT/'full-labeling'
    payload={'contents':[{'role':'user','parts':[{'text':text},
        {'inlineData':{'mimeType':mime,'data':base64.b64encode(image).decode()}}]}],
        'generationConfig':{'responseMimeType':'application/json','responseJsonSchema':definition,
            'thinkingConfig':{'thinkingLevel':'MINIMAL'},'temperature':0,'maxOutputTokens':MAX_OUTPUT}}
    with (nullcontext(provider_client) if provider_client is not None else client()) as c:
        count=ledger.prior_count(key)
        if count is None:
            if not limiter.wait(0,stop):return None
            ledger.reserve_count(key)
            count_record={'item_id':job['item_id'],'job_sha256':key,'binding':job['binding'],
                'stage':'countTokens','started_at':datetime.now(timezone.utc).isoformat(),'generation_attempts':0}
            count_path=folder/'token-receipts'/(key+'.json')
            try:counted=c.post(API+MODEL+':countTokens',json={'contents':payload['contents']})
            except httpx.HTTPError as error:
                save(count_path,count_record|{'status':'transport_error','error_type':type(error).__name__})
                ledger.finish_job(key,'count_transport_error')
                if halt_on_individual_failure:stop.set()
                return None
            count_body=counted.text.replace(c.headers.get('x-goog-api-key',''),'[REDACTED]')
            save(count_path,count_record|{'http_status':counted.status_code,'response_body':count_body,
                'finished_at':datetime.now(timezone.utc).isoformat()})
            if counted.status_code!=200:
                ledger.finish_job(key,'count_http_'+str(counted.status_code))
                if counted.status_code==429 and hasattr(limiter,'rate_limited'):
                    limiter.rate_limited(counted.headers,count_body,stop)
                    return {'status':'rate_limited','stage':'countTokens','http_status':429}
                if halt_on_individual_failure or counted.status_code in (401,403):stop.set()
                return None
            count=counted.json()['totalTokens']
            ledger.counted(key,count)
        if count>MAX_COUNTED_INPUT:ledger.finish_job(key,'input_token_limit');return None
        reserved_input=count+len(json.dumps(definition,ensure_ascii=False))+SCHEMA_MARGIN
        reserve=(reserved_input*INPUT_PRICE+MAX_OUTPUT*OUTPUT_PRICE)/1e6
        # Pacing uses the real count plus a safety margin; the dollar guard still
        # reserves the larger schema-character/output ceiling for every request.
        rate_input = count+SCHEMA_MARGIN
        if not limiter.wait(rate_input,stop):return None
        ledger.reserve_generation(key,reserve)
        record={'item_id':job['item_id'],'job_sha256':key,'model':MODEL,'binding':job['binding'],
            'input_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
            'counted_input_tokens':count,'rate_input_tokens':rate_input,'reserved_input_tokens':reserved_input,'reserved_usd':reserve,
            'max_output_tokens':MAX_OUTPUT,'provider_calls':1,'started_at':datetime.now(timezone.utc).isoformat()}
        destination=folder/'receipts'/(key+'.json');started=time.perf_counter()
        try:response=c.post(API+MODEL+':generateContent',json=payload)
        except httpx.HTTPError as error:
            record.update(status='transport_unknown_usage',error_type=type(error).__name__)
            save(destination,record);ledger.finish_generation(key,record['status'],None)
            if halt_on_individual_failure:stop.set()
            return record
        safe_body=response.text.replace(c.headers.get('x-goog-api-key',''),'[REDACTED]')
        record.update(http_status=response.status_code,elapsed_ms=(time.perf_counter()-started)*1000,
            response_body=safe_body,finished_at=datetime.now(timezone.utc).isoformat(),status='received_unvalidated')
        # Body contains model result or error, never the request's image or key.
        save(destination,record)
        if response.status_code!=200:
            record['status']='provider_http_'+str(response.status_code)
            save(destination,record);ledger.finish_generation(key,record['status'],None)
            if response.status_code==429 and hasattr(limiter,'rate_limited'):
                limiter.rate_limited(response.headers,safe_body,stop)
                return record|{'rate_limited':True}
            if halt_on_individual_failure or response.status_code in (401,403):stop.set()
            return record
        body=response.json();usage=body.get('usageMetadata')
        if not usage or 'promptTokenCount' not in usage or 'candidatesTokenCount' not in usage:
            record['status']='usage_unknown';save(destination,record)
            ledger.finish_generation(key,'usage_unknown',None)
            if halt_on_individual_failure:stop.set()
            return record
        actual=(usage['promptTokenCount']*INPUT_PRICE+
            (usage['candidatesTokenCount']+usage.get('thoughtsTokenCount',0))*OUTPUT_PRICE)/1e6
        record.update(usage=usage,actual_usd=actual,response_model=body.get('modelVersion'),
            finish_reason=body.get('candidates',[{}])[0].get('finishReason'))
        parts=body.get('candidates',[{}])[0].get('content',{}).get('parts',[])
        raw=''.join(p.get('text','') for p in parts if not p.get('thought'))
        record['raw_output']=raw;save(destination,record)
        ledger.finish_generation(key,'received_unvalidated',actual)
        if usage['promptTokenCount']>min(reserved_input,rate_input) or actual>reserve:
            stop.set();ledger.finish_job(key,'reservation_exceeded');return record
        try:
            record['value']=json.loads(raw,object_pairs_hook=unique_object)
            record['status']='ok' if record['finish_reason']=='STOP' else 'incomplete_output'
        except ValueError:record['status']='invalid_json'
        save(destination,record)
        return record


if __name__=='__main__':print(json.dumps(metadata(),ensure_ascii=False))
