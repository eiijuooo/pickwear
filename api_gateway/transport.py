"""Internal calls use a single wall-clock budget including one retry."""
import asyncio
import time
import httpx
import json
from time import perf_counter
from common.ai_policy import CURRENT
from common import ai_identity

SEARCH_TIMEOUT=3.0
REC_TIMEOUT=2.0
MAX_ATTEMPTS=2


class DependencyUnavailable(RuntimeError):pass
class SearchUnavailable(DependencyUnavailable):
    def __init__(self, details):
        super().__init__('image_embedding_unavailable')
        self.details = {key: details[key] for key in ('error', 'trace') if key in details}
class VersionMismatch(DependencyUnavailable):pass
class InternalRejected(ValueError):
    def __init__(self,status,reason):self.status,self.reason=status,reason;super().__init__(reason)


class InternalClient:
    def __init__(self):self.client=httpx.AsyncClient(trust_env=False)
    async def call(self,url,path,payload,version,request_id,seconds,ai_allowed=True,redis_unavailable=False):
        deadline=time.time()+seconds
        history=[]
        for attempt in range(MAX_ATTEMPTS):
            remaining=deadline-time.time()
            if remaining<=0:break
            try:
                headers={"X-Request-ID":request_id,"X-Deadline-Unix":str(deadline),"X-AI-Allow":"1" if attempt==0 and ai_allowed else "0"}
                policy=CURRENT.get()
                if path=='/search' and policy is not None:
                    headers.update(ai_identity.headers(policy.member_id,request_id,str(deadline)))
                if redis_unavailable:headers['X-Redis-Unavailable']='1'
                started=perf_counter()
                encoded=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
                request_ms=(perf_counter()-started)*1000
                remaining-=request_ms/1000
                if remaining<=0:break
                headers['Content-Type']='application/json'
                started=perf_counter()
                response=await asyncio.wait_for(self.client.post(url+path,content=encoded,headers=headers,timeout=remaining),remaining)
                http_ms=(perf_counter()-started)*1000
                started=perf_counter()
                try:value=response.json()
                except ValueError:raise DependencyUnavailable("invalid_internal_response") from None
                if not isinstance(value,dict):raise DependencyUnavailable("invalid_internal_response")
                if value.get("catalog_version")!=version:raise VersionMismatch("catalog_version_mismatch")
                if path == '/search' and response.status_code == 503 and value.get('error') == 'image_embedding_unavailable':
                    raise SearchUnavailable(value)
                if response.status_code>=500:raise DependencyUnavailable(value.get("error","dependency_failed"))
                if response.status_code!=200:raise InternalRejected(response.status_code,value.get("error","internal_request_rejected"))
                value["internal_attempts"]=attempt+1
                value["internal_retry_history"]=history
                value['internal_timing']={'request_serialization_ms':request_ms,'http_roundtrip_ms':http_ms,
                    'response_decode_ms':(perf_counter()-started)*1000,'remote_server_timing':response.headers.get('server-timing'),
                    'upstream_request_id':value.get('request_id')}
                return value
            except (VersionMismatch, SearchUnavailable):raise
            except asyncio.TimeoutError:
                # wait_for consumed the entire remaining shared budget. A
                # positive wall-clock remainder (timer resolution/clock drift)
                # must not permit another request after this cancellation.
                history.append({"attempt":attempt+1,"status":"failed","ai_allowed":attempt==0 and ai_allowed})
                break
            except (httpx.HTTPError,DependencyUnavailable):
                history.append({"attempt":attempt+1,"status":"failed","ai_allowed":attempt==0 and ai_allowed})
                continue
        raise DependencyUnavailable("dependency_unavailable")
    async def health(self,url,version):
        try:
            response=await asyncio.wait_for(self.client.get(url+"/health",timeout=1),1)
            body=response.json()
            return response.status_code==200 and body.get("catalog_version")==version
        except (httpx.HTTPError,ValueError,asyncio.TimeoutError):return False
