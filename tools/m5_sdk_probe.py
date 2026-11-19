"""Offline SDK serialization: intercept HTTP before transport, never use real key."""
import json,sys
from pathlib import Path
from unittest.mock import patch
import httpx2 as httpx
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from common.ai_gateway import Gateway
capture=[]
def intercept(self,request,**kwargs):
    capture.append({'path':request.url.path,'generationConfig':json.loads(request.content)['generationConfig']})
    return httpx.Response(200,request=request,json={'candidates':[{'content':{'parts':[{'text':'["ok"]'}]}}]})
schema=json.loads((ROOT/'common/prompts/explain.schema.json').read_text());schema.update(minItems=1,maxItems=1)
with patch('httpx2.Client.send',intercept),patch('socket.getaddrinfo',side_effect=AssertionError('offline_only')):
    Gateway(config={'LLM_API_KEY':'isolated-offline-token','GENERATION_THINKING_LEVEL':'MINIMAL'}).provider_call('generate','gemini-3.6-flash','offline probe',schema,5)
target=ROOT/'evaluation/reports/m5/sdk_wire_before.json'
if target.exists():raise RuntimeError('preserve_evidence')
target.write_text(json.dumps(capture,indent=2),encoding='utf-8');print(json.dumps(capture))
