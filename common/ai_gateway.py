"""Only AI SDK import/call site; fail closed without shared limits or request policy."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import base64
import io
import json
import os
from pathlib import Path
from threading import BoundedSemaphore, local, Lock
from dataclasses import dataclass
from time import perf_counter
import numpy as np
from PIL import Image, ImageOps
from dotenv import dotenv_values
from jsonschema import Draft202012Validator, ValidationError as SchemaError
from common.ai_policy import CURRENT
from common.redis_state import RedisState, StateUnavailable
from common.ai_errors import provider_error
from common.ai_audit import emit
from common.ai_state import SerializedState

DIMENSION = 768
EMBEDDING_MODEL = "gemini-embedding-2"
CACHE_SECONDS = 7*24*60*60
DAILY_SECONDS = 2*24*60*60
EMBED_TIMEOUT = 3.0
GEN_TIMEOUT = 5.0
MAX_WORKERS = 4
IMAGE_MAX_EDGE = 768
JPEG_QUALITY = 90
INPUT_PROTOCOL = "target-v1-pillow-exif-rgb-jpeg768-q90-v1"
THINKING_LEVEL='MINIMAL'
PHOTO_MAX_OUTPUT_TOKENS=2048
PHOTO_TEMPERATURE=0
PROMPTS = Path(__file__).resolve().parent / "prompts"
EXECUTOR = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="ai-provider")
SLOTS = BoundedSemaphore(MAX_WORKERS)
PROVIDER_TIMING = local()
from common.ai_limits import PHOTO_KEYS, RESERVE_LUA, LimitConfigurationError, reserve
RELEASE_LUA="for _,k in ipairs(KEYS) do redis.call('DECR',k) end;return 1"

class AIUnavailable(RuntimeError): pass
class AIInvalidOutput(ValueError): pass

@dataclass
class ProviderResult:
    value:object
    metadata:dict

def key_status(value):
    if value is None:return 'missing'
    if not value.strip():return 'empty'
    lowered=value.strip().lower()
    if lowered in ('your_api_key','your-api-key','example','changeme','replace_me','test','xxx') or lowered.startswith(('<','your_','replace_')):
        return 'example'
    return 'present'

@lru_cache(maxsize=1)
def configuration():
    values = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    keys = ("AI_DISABLED", "LLM_PROVIDER", "QUERY_EMBEDDING_MODEL", "GENERATION_MODEL", "GENERATION_THINKING_LEVEL", "EMBEDDING_DIM", "AI_DAILY_LIMIT",
            "AI_RUN_ID","AI_RUN_GENERATION_LIMIT","AI_RUN_EMBEDDING_LIMIT", *PHOTO_KEYS)
    return {**values, **{k: os.environ[k] for k in keys if k in os.environ}}

def public_configuration():
    config=configuration()
    return {'ai_disabled':config.get('AI_DISABLED','1')=='1','generation_model':config.get('GENERATION_MODEL'),
        'thinking_level':config.get('GENERATION_THINKING_LEVEL',THINKING_LEVEL),'embedding_model':config.get('QUERY_EMBEDDING_MODEL'),
        'key_status':key_status(config.get('LLM_API_KEY')),
        'usage_policy':{'run_id':config.get('AI_RUN_ID'),'generation_limit':config.get('AI_RUN_GENERATION_LIMIT'),
                        'embedding_limit':config.get('AI_RUN_EMBEDDING_LIMIT'),'daily_limit':config.get('AI_DAILY_LIMIT'),'daily_basis':'UTC'}}

def failure_category(error):
    if isinstance(error,TimeoutError) or 'Timeout' in type(error).__name__:return 'timeout'
    code=getattr(error,'code',None)
    return {401:'key_authentication',403:'permission',404:'model_or_endpoint',429:'quota',400:'request_or_schema'}.get(code,'provider_transport_or_server')

def image_input(body):
    with Image.open(io.BytesIO(body)) as source:
        source.seek(0)
        image = ImageOps.exif_transpose(source).convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert("RGB")
        image.thumbnail((IMAGE_MAX_EDGE, IMAGE_MAX_EDGE), Image.Resampling.LANCZOS)
        out = io.BytesIO(); image.save(out, "JPEG", quality=JPEG_QUALITY)
        return out.getvalue()

def validate_vector(value):
    try: vector = np.asarray(value, dtype=np.float32)
    except (ValueError, TypeError): raise AIInvalidOutput("embedding_type") from None
    if vector.shape != (DIMENSION,) or not np.isfinite(vector).all():
        raise AIInvalidOutput("embedding_shape_or_nonfinite")
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm <= 0: raise AIInvalidOutput("embedding_zero_norm")
    return (vector/norm).tolist()

def omit_generation_server_deadline(request):
    # SDK derives this server instruction from the local socket timeout. Gemini
    # generation rejects values below 10s. Keep the local timeout/future deadline;
    # omit the incompatible optional server instruction, not the client limit.
    request.headers.pop('X-Server-Timeout',None)

@lru_cache(maxsize=1)
def sdk_modules():
    from google import genai
    from google.genai import types
    return genai,types

def prepare_sdk():
    """Prepare imports and connection pool before readiness; no network request."""
    if configuration().get('AI_DISABLED','1')=='1':return 'disabled'
    try:sdk_modules()
    except ImportError:return 'unavailable'
    if key_status(configuration().get('LLM_API_KEY'))=='present':instance().client(None)
    return 'ready'

def request_timing(request):
    timing=getattr(PROVIDER_TIMING,'value',None)
    if timing is not None:timing['request_dispatch_ms']=(perf_counter()-PROVIDER_TIMING.started)*1000
    if request.url.path.endswith(':generateContent'):omit_generation_server_deadline(request)

def response_timing(response):
    timing=getattr(PROVIDER_TIMING,'value',None)
    if timing is not None:timing['response_headers_ms']=(perf_counter()-PROVIDER_TIMING.started)*1000

def close_clients():
    if instance.cache_info().currsize:instance().close()

class Gateway:
    def __init__(self, state=None, config=None, provider=None):
        self.state = SerializedState(state or RedisState())
        self.config = config if config is not None else configuration()
        self.provider = provider
        self._clients={}
        self._client_lock=Lock()

    def client(self,api_version):
        genai,types=sdk_modules()
        with self._client_lock:
            if api_version not in self._clients:
                options=types.HttpOptions(timeout=int(GEN_TIMEOUT*1000),api_version=api_version,
                    retry_options=types.HttpRetryOptions(attempts=1),
                    client_args={'event_hooks':{'request':[request_timing],'response':[response_timing]}})
                self._clients[api_version]=genai.Client(api_key=self.config['LLM_API_KEY'],http_options=options)
            return self._clients[api_version]

    def close(self):
        with self._client_lock:
            for client in self._clients.values():client.close()
            self._clients.clear()

    def metric(self, point, result):
        try: self.state.increment(f"metrics:ai_result:{point}:{result}")
        except StateUnavailable: pass

    def provider_call(self, kind, model, payload, schema, timeout):
        if self.provider: return self.provider(kind, model, payload, schema, timeout)
        prepared=perf_counter()
        timing=getattr(PROVIDER_TIMING,'value',None)
        if timing is None:timing={}
        PROVIDER_TIMING.value=timing;PROVIDER_TIMING.started=prepared
        genai,types=sdk_modules()
        timing['sdk_import_ms']=(perf_counter()-prepared)*1000
        options = types.HttpOptions(timeout=max(1, int(timeout*1000)), retry_options=types.HttpRetryOptions(attempts=1))
        started=perf_counter()
        preparation_ms=(started-prepared)*1000
        client=self.client(self.config.get('GENERATION_API_VERSION') if not kind.startswith('embed') else None)
        if client:
            timing['client_ready_ms']=(perf_counter()-prepared)*1000
            if kind.startswith("embed"):
                contents = types.Part.from_bytes(data=payload, mime_type="image/jpeg") if kind == "embed_image" else payload
                response = client.models.embed_content(model=model, contents=contents,
                    config=types.EmbedContentConfig(output_dimensionality=DIMENSION,http_options=options))
                value=response.embeddings[0].values
            else:
                contents=payload
                if kind=='generate_photo':
                    photo=json.loads(payload)
                    contents=[photo['prompt'],types.Part.from_bytes(
                        data=base64.b64decode(photo['image_base64']),mime_type='image/jpeg')]
                response = client.models.generate_content(model=model, contents=contents,
                    config=types.GenerateContentConfig(http_options=options,response_mime_type="application/json", response_json_schema=schema,
                        **({'max_output_tokens':PHOTO_MAX_OUTPUT_TOKENS,'temperature':PHOTO_TEMPERATURE} if kind=='generate_photo' else {}),
                        thinking_config=types.ThinkingConfig(thinking_level=self.config.get('GENERATION_THINKING_LEVEL',THINKING_LEVEL),include_thoughts=False)))
                timing['provider_response_received']=True
                timing['provider_completed_ms']=(perf_counter()-prepared)*1000
                parse_started=perf_counter()
                try:value=json.loads(response.text)
                except (ValueError,TypeError):raise AIInvalidOutput('generation_invalid_json') from None
                finally:timing['output_parse_ms']=(perf_counter()-parse_started)*1000
            timing.setdefault('provider_completed_ms',(perf_counter()-prepared)*1000)
            usage=getattr(response,'usage_metadata',None)
            usage_fields=('prompt_token_count','candidates_token_count','thoughts_token_count','total_token_count','cached_content_token_count')
            return ProviderResult(value,{'requested_model':model,'response_model':getattr(response,'model_version',None),
                'provider_ms':timing['provider_completed_ms']-preparation_ms,'sdk_preparation_ms':preparation_ms,'usage':{k:getattr(usage,k,None) for k in usage_fields} if usage else None})

    def invoke(self, point, kind, payload, schema, validator):
        started=perf_counter();policy=CURRENT.get()
        if policy is None or point not in policy.allowed:raise AIUnavailable('ai_not_allowed')
        record={"point":point,"kind":kind,"provider_calls":0,"status":"skipped",
                'started_at':datetime.now(timezone.utc).isoformat(),
                'remaining_at_start_seconds':policy.remaining(), 'provider_response_received':False}
        policy.records.append(record)
        self.metric(point,kind+"_attempt")
        try:return self._invoke(point,kind,payload,schema,validator,record)
        except AIUnavailable as error:
            record.setdefault('reason',str(error))
            record['status']='fail' if record['provider_calls'] else 'skipped'
            raise
        finally:
            record['elapsed_ms']=(perf_counter()-started)*1000
            record['finished_at']=datetime.now(timezone.utc).isoformat()
            emit(policy,self.config,record)

    def _invoke(self, point, kind, payload, schema, validator, record):
        policy = CURRENT.get()
        if policy is None or point not in policy.allowed: raise AIUnavailable("ai_not_allowed")
        if policy.remaining()<=0:raise AIUnavailable('deadline_exhausted')
        if self.config.get("AI_DISABLED", "1") == "1":
            record["reason"] = "ai_disabled"; raise AIUnavailable("ai_disabled")
        if self.config.get("LLM_PROVIDER") != "gemini" or key_status(self.config.get("LLM_API_KEY"))!='present':
            record["reason"] = "ai_not_configured"; raise AIUnavailable("ai_not_configured")
        model = self.config.get("QUERY_EMBEDDING_MODEL") if point == "A3" else self.config.get("GENERATION_MODEL")
        record['requested_model']=model
        if point!='A3':record['thinking_level']=self.config.get('GENERATION_THINKING_LEVEL',THINKING_LEVEL)
        try:configured_dimension=int(self.config.get("EMBEDDING_DIM",0))
        except (TypeError,ValueError):raise AIUnavailable("model_contract_mismatch") from None
        if not model or point == "A3" and (model != EMBEDDING_MODEL or configured_dimension != DIMENSION):
            raise AIUnavailable("model_contract_mismatch")
        hashed = hashlib.sha256(payload if isinstance(payload,bytes) else payload.encode()).hexdigest()
        parts=[model,DIMENSION,INPUT_PROTOCOL,kind,hashed,schema]
        if point!='A3':parts+=['generation-v2',self.config.get('AI_DISABLED','1'),self.config.get('GENERATION_THINKING_LEVEL',THINKING_LEVEL)]
        if point!='A3' and self.config.get('GENERATION_API_VERSION'):
            parts.append({'api_version':self.config['GENERATION_API_VERSION']})
        contract = json.dumps(parts,sort_keys=True)
        cache_key = ("cache:query_embedding:" if point == "A3" else "cache:search_intent:") + hashlib.sha256(contract.encode()).hexdigest()
        try:
            cache_started=perf_counter()
            try:cached = self.state.get(cache_key)
            finally:record['cache_lookup_ms']=(perf_counter()-cache_started)*1000
            if cached is not None:
                validation_started=perf_counter()
                try:value = validator(cached['value'] if point!='A3' else cached)
                finally:record['validation_ms']=(perf_counter()-validation_started)*1000
                if point!='A3':record['cached_metadata']=cached.get('metadata')
                record["status"] = "cache"
                self.metric(point,"cache"); self.metric(point,kind+"_cache")
                return value
        except StateUnavailable:
            record["reason"] = "redis_limit_unavailable"; raise AIUnavailable("redis_limit_unavailable") from None
        except AIInvalidOutput: self.metric(point,"invalid_cache")
        from common.photo_search_policy import PHOTO_GENERATION_SECONDS
        maximum = PHOTO_GENERATION_SECONDS if kind == 'generate_photo' else GEN_TIMEOUT
        timeout = min(EMBED_TIMEOUT if point == "A3" else maximum, policy.remaining())
        if timeout <= 0: raise AIUnavailable("deadline_exhausted")
        if not SLOTS.acquire(blocking=False): raise AIUnavailable("provider_busy")
        submitted = False
        try:
            timing={}
            def execute():
                PROVIDER_TIMING.value=timing
                try:
                    remaining=min(timeout,policy.remaining())
                    if remaining<=0:raise AIUnavailable('deadline_exhausted')
                    try:ledger_keys=reserve(self.state,policy,self.config,point,kind,record)
                    except LimitConfigurationError:
                        record.update(limit_scope='configuration',limit_blockers=[{'scope':'configuration','reset_at':None}],reset_at=None)
                        raise AIUnavailable('ai_limit_configuration_invalid') from None
                    if ledger_keys is None:raise AIUnavailable('ai_call_limit')
                    remaining=min(remaining,policy.remaining())
                    if remaining<=0:
                        self.state.eval(RELEASE_LUA,ledger_keys,[])
                        raise AIUnavailable('deadline_exhausted')
                    record.update(provider_calls=1,status='provider',timeout_seconds=remaining,
                                  remaining_before_provider_seconds=policy.remaining())
                    self.metric(point,kind+'_provider')
                    emit(policy,self.config,record,'attempt_started')
                    return self.provider_call(kind,model,payload,schema,remaining)
                finally:
                    PROVIDER_TIMING.value=None
                    SLOTS.release()
            future = EXECUTOR.submit(execute); submitted = True
            started=perf_counter()
            try:response=future.result(timeout=timeout)
            finally:
                record['wait_ms']=(perf_counter()-started)*1000
                record['provider_timing']=dict(timing)
                record['provider_response_received']=bool(timing.get('provider_response_received'))
            if isinstance(response,ProviderResult):record.update(response.metadata);response=response.value
            record['provider_response_received']=True
            if policy.remaining()<=0:raise AIUnavailable('deadline_exhausted')
            validation_started=perf_counter()
            try:value = validator(response)
            finally:record['validation_ms']=(perf_counter()-validation_started)*1000
            record["status"] = "ok"; self.metric(point,"ok")
            cached_value=value if point=='A3' else {'value':value,'metadata':{k:record.get(k) for k in ('requested_model','response_model','provider_ms','usage')}}
            try: self.state.set(cache_key,cached_value,CACHE_SECONDS)
            except StateUnavailable: record["cache_write"] = "unavailable"
            return value
        except AIInvalidOutput as error:
            record.update(status='fail',reason=str(error),failure_category='output_schema',error_phase='provider_output_validation');self.metric(point,"fail");raise
        except (StateUnavailable,AIUnavailable) as error:
            record["status"] = "fail" if record["provider_calls"] else "skipped"
            record["reason"] = "redis_limit_unavailable" if isinstance(error,StateUnavailable) else str(error)
            if record["provider_calls"]:self.metric(point,"fail")
            raise AIUnavailable(record["reason"]) from None
        except Exception as error:
            record.update(status='fail',failure_category=failure_category(error))
            record['error_phase']='provider_http' if getattr(error,'code',None) else 'local_sdk_validation' if isinstance(error,ValueError) else 'local_sdk_or_transport'
            record['provider_error']=provider_error(error,(self.config.get('LLM_API_KEY'),))
            self.metric(point,"fail");raise AIUnavailable(record['failure_category']) from None
        finally:
            if not submitted: SLOTS.release()

    def embed_text(self,text):
        if not isinstance(text,str) or not text.strip():raise AIInvalidOutput("invalid_embedding_text")
        prefix = (PROMPTS/"embedding_text.txt").read_text(encoding="utf-8")
        return self.invoke("A3","embed_text",prefix.strip()+" "+text,None,validate_vector)
    def embed_image(self,body):
        try:payload=image_input(body)
        except (OSError,ValueError,TypeError):raise AIInvalidOutput("invalid_embedding_image") from None
        return self.invoke("A3","embed_image",payload,None,validate_vector)
    def generate(self,point,prompt,schema):
        Draft202012Validator.check_schema(schema)
        def validate(value):
            try: Draft202012Validator(schema).validate(value)
            except SchemaError: raise AIInvalidOutput("generation_schema_mismatch") from None
            return value
        return self.invoke(point,"generate",prompt,schema,validate)
    def complete_json(self,prompt,schema): return self.generate("A4",prompt,schema)
    def observe_photo(self,body,prompt,schema):
        """Candidate A4 image observation; existing request/run/daily limits apply."""
        Draft202012Validator.check_schema(schema)
        payload=json.dumps({'prompt':prompt,'image_base64':base64.b64encode(image_input(body)).decode()},sort_keys=True)
        def validate(value):
            try:Draft202012Validator(schema).validate(value)
            except SchemaError:raise AIInvalidOutput('photo_observation_schema_mismatch') from None
            return value
        return self.invoke('A4','generate_photo',payload,schema,validate)
    def complete_list(self,prompt,n,max_len,output_validator=None):
        schema=json.loads((PROMPTS/"explain.schema.json").read_text(encoding="utf-8"))
        schema.update(minItems=n,maxItems=n)
        schema["items"]["maxLength"]=max_len
        def validate(value):
            try:Draft202012Validator(schema).validate(value)
            except SchemaError:raise AIInvalidOutput('generation_schema_mismatch') from None
            return output_validator(value) if output_validator else value
        return self.invoke('A5','generate',prompt,schema,validate)

@lru_cache(maxsize=1)
def instance(): return Gateway()
def embed_text(text): return instance().embed_text(text)
def embed_image(body): return instance().embed_image(body)
def complete_json(prompt,schema): return instance().complete_json(prompt,schema)
def observe_photo(body,prompt,schema): return instance().observe_photo(body,prompt,schema)
def complete_list(prompt,n,max_len,output_validator=None): return instance().complete_list(prompt,n,max_len,output_validator)
