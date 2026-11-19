import io
import time
import unittest
import base64
from pathlib import Path
from threading import Event
from PIL import Image
from common.ai_gateway import Gateway,AIUnavailable,AIInvalidOutput,image_input
from common.ai_policy import AIPolicy,request_policy
from common.redis_state import StateUnavailable
from common.catalog import Catalog
from search_engine.engine import SearchEngine


class Ledger:
    def __init__(self):self.values={};self.down=False
    def get(self,key):
        if self.down:raise StateUnavailable()
        return self.values.get(key)
    def set(self,key,value,ttl):self.values[key]=value
    def increment(self,key):self.values[key]=self.values.get(key,0)+1
    def eval(self,script,keys,args):
        if self.down:raise StateUnavailable()
        if not args:
            for key in keys:self.values[key]-=1
            return 1
        if self.values.get(keys[0],0)>=args[0] or self.values.get(keys[1],0)>=args[1]:return 0
        for key in keys:self.increment(key)
        return 1


CONFIG={"AI_DISABLED":"0","LLM_PROVIDER":"gemini","LLM_API_KEY":"isolated-test-token",
        "QUERY_EMBEDDING_MODEL":"gemini-embedding-2","EMBEDDING_DIM":"768","GENERATION_MODEL":"gemini-3.1-flash-lite","AI_DAILY_LIMIT":"10"}


class AITests(unittest.TestCase):
    def test_search_prioritizes_two_embeddings_and_skips_q3(self):
        catalog=Catalog(Path(__file__).resolve().parents[1]/'data')
        calls=[];gateway=Gateway(Ledger(),CONFIG,lambda *a:calls.append(a[0]) or catalog.matrix[0].tolist())
        image=io.BytesIO();Image.new('RGB',(240,240)).save(image,'PNG')
        with request_policy(AIPolicy('search-two',frozenset(['A3','A4']),time.time()+3,2,.6)):
            result=SearchEngine(catalog,ai=gateway,ai_disabled=False).search({'query':'차분한 분위기 셔츠','image_base64':base64.b64encode(image.getvalue()).decode()})
        self.assertEqual(calls,['embed_text','embed_image'])
        self.assertEqual(result['ai']['provider_calls'],2)
        self.assertEqual(next(t for t in result['trace'] if t['stage']=='Q3')['note'],'ai_budget_exhausted')
    def test_shared_request_cap_cache_and_disabled(self):
        ledger=Ledger();calls=[]
        gateway=Gateway(ledger,CONFIG,lambda *args:calls.append(args) or [1.0]*768)
        policy=AIPolicy("r",frozenset(["A3","A4"]),time.time()+5,max_calls=2)
        with request_policy(policy):
            self.assertEqual(len(gateway.embed_text("a")),768)
            gateway.embed_text("a")
            gateway.embed_text("b")
            with self.assertRaises(AIUnavailable):gateway.embed_text("c")
        with request_policy(AIPolicy("r",frozenset(["A3"]),time.time()+5,max_calls=2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text("d")
        self.assertEqual(len(calls),2)
        self.assertEqual(ledger.values["metrics:ai_result:A3:cache"],1)
        gateway.config={**CONFIG,"AI_DISABLED":"1"}
        with request_policy(AIPolicy("off",frozenset(["A3"]),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text("a")
        self.assertEqual(len(calls),2)
    def test_daily_limit_and_redis_failure_fail_closed(self):
        ledger=Ledger();calls=[];gateway=Gateway(ledger,{**CONFIG,"AI_DAILY_LIMIT":"1"},lambda *a:calls.append(a) or [1.0]*768)
        for i in range(2):
            with request_policy(AIPolicy(str(i),frozenset(["A3"]),time.time()+5,2)):
                if i==0:gateway.embed_text(str(i))
                else:
                    with self.assertRaises(AIUnavailable):gateway.embed_text(str(i))
        ledger.down=True
        with request_policy(AIPolicy("down",frozenset(["A3"]),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text("new")
        self.assertEqual(len(calls),1)
    def test_invalid_vectors_json_lengths_and_model_no_substitution(self):
        gateway=Gateway(Ledger(),CONFIG,lambda *a:self.fail('invalid input must not reach provider'))
        with self.assertRaises(AIInvalidOutput):gateway.embed_image(b'broken')
        with self.assertRaises(AIInvalidOutput):gateway.embed_text('')
        for value in ([0.0]*768,[1.0]*767,[float('nan')]*768,[float('inf')]*768):
            gateway=Gateway(Ledger(),CONFIG,lambda *a:value)
            with request_policy(AIPolicy("r",frozenset(["A3"]),time.time()+5,2)):
                with self.assertRaises(AIInvalidOutput):gateway.embed_text("q")
        for value in ({"color":"not_allowed"},["too long"],["a","b"]):
            gateway=Gateway(Ledger(),CONFIG,lambda *a:value)
            with request_policy(AIPolicy("r",frozenset(["A4","A5"]),time.time()+5,2)):
                with self.assertRaises(AIInvalidOutput):
                    if isinstance(value,dict):gateway.complete_json("p",{"type":"object","properties":{"color":{"enum":["black"]}},"required":["color"],"additionalProperties":False})
                    else:gateway.complete_list("p",1,3)
        gateway=Gateway(Ledger(),{**CONFIG,"QUERY_EMBEDDING_MODEL":"different"},lambda *a:self.fail("no model substitution"))
        with request_policy(AIPolicy("r",frozenset(["A3"]),time.time()+5,2)):
            with self.assertRaises(AIUnavailable):gateway.embed_text("q")
    def test_deadline_timeout_and_disallowed_policy(self):
        release=Event()
        gateway=Gateway(Ledger(),CONFIG,lambda *a:release.wait(1) or [1.0]*768)
        try:
            start=time.perf_counter()
            with request_policy(AIPolicy("r",frozenset(["A3"]),time.time()+.05,2)):
                with self.assertRaises(AIUnavailable):gateway.embed_text("q")
            self.assertLess(time.perf_counter()-start,.3)
            with request_policy(AIPolicy("outfit",frozenset(),time.time()+5,0)):
                with self.assertRaises(AIUnavailable):gateway.embed_text("q")
        finally:release.set()
    def test_cache_model_schema_input_contract_and_image_format(self):
        ledger=Ledger();calls=[]
        gateway=Gateway(ledger,CONFIG,lambda *a:calls.append(a) or {"value":1})
        schema={"type":"object","properties":{"value":{"type":"integer"}},"required":["value"]}
        with request_policy(AIPolicy("r",frozenset(["A4"]),time.time()+5,4)):
            gateway.complete_json("x",schema);gateway.complete_json("x",schema)
            gateway.config={**CONFIG,"GENERATION_MODEL":"other-explicit-model"}
            gateway.complete_json("x",schema)
        self.assertEqual(len(calls),2)
        b=io.BytesIO();Image.new("RGBA",(1000,500),(0,0,0,0)).save(b,"PNG")
        result=Image.open(io.BytesIO(image_input(b.getvalue())))
        self.assertEqual(result.format,"JPEG");self.assertEqual(result.size,(768,384))
