"""Run inside isolated gateway only: one last explicit A5 diagnostic attempt."""
import asyncio,json,time
from pathlib import Path
from common import ai_gateway
from common.ai_policy import AIPolicy,request_policy
from common.redis_state import RedisState
from api_gateway import accounts
from api_gateway.service import Work
from types import SimpleNamespace
from common.catalog import Catalog

TAGS=('thinking','minimal','not supported','unsupported','not found','not available','invalid api key',
      'api key not valid','permission','quota','billing','response_json_schema','response_schema',
      'additionalproperties','minlength','maxlength','include_thoughts','include thoughts','invalid argument',
      'only supported','generatecontent','api version','model','json','schema','thinking level')

async def main():
    state=RedisState();before={p:int(state.get('metrics:ai_calls:'+p) or 0) for p in ('A3','A4','A5')}
    assert sum(before.values())==5,'exactly one diagnostic attempt remains'
    gateway=ai_gateway.instance();original=gateway.provider_call;diagnostic={}
    def provider(*args):
        try:return original(*args)
        except Exception as error:
            message=str(getattr(error,'message','')).lower()
            diagnostic.update(code=getattr(error,'code',None),tags=[tag for tag in TAGS if tag in message])
            # Only fixed, reviewed phrases, never exception text/credentials.
            for phrase in ('thinking level is not supported','thinking is not supported','unsupported thinking level',
                           'unknown name','invalid json payload','model is not supported','api key not valid',
                           'requires a paid','not enabled','not allowed','permission denied'):
                if phrase in message:diagnostic.setdefault('phrases',[]).append(phrase)
            raise
    gateway.provider_call=provider
    catalog=Catalog(Path('/data'));item=next(iter(catalog.items))
    service=SimpleNamespace(catalog=catalog)
    policy=AIPolicy('m4-live-diagnostic-six',frozenset(['A5']),time.time()+5,1)
    started=time.perf_counter()
    with request_policy(policy):
        work=Work(policy.request_id)
        body=await accounts.explain(service,{'item_ids':[item],'context':'상품의 색상과 형태를 간결하게 설명해 주세요'},work)
    after={p:int(state.get('metrics:ai_calls:'+p) or 0) for p in before}
    print(json.dumps({'before':before,'after':after,'ms':(time.perf_counter()-started)*1000,
        'records':policy.records,'diagnostic':diagnostic,'body':body,'trace':work.pipe.trace},ensure_ascii=False))

asyncio.run(main())
