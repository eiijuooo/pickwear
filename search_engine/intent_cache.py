"""SPEC 10.4 one-hour cache for rule parsing; parser itself remains pure."""
import hashlib
import json
from pathlib import Path
from common.redis_state import StateUnavailable
from search_engine.query_parser import parse_details

RULE_TTL=3600
ROOT=Path(__file__).resolve().parents[1]
RULE_FILES=('search_engine/query_parser.py','search_engine/color_intent.py','common/search_terms.py','common/category_l2.py','common/schema.py')


class IntentCache:
    def __init__(self,state,version):
        self.state,self.version=state,version
        self.contract=hashlib.sha256(b''.join((ROOT/p).read_bytes() for p in RULE_FILES)).hexdigest()
    def parse(self,query):
        key='cache:search_intent:rule:'+hashlib.sha256(json.dumps([self.version,self.contract,query],ensure_ascii=False).encode()).hexdigest()
        try:
            cached=self.state.get(key)
            if cached is not None:return cached,{'source':'cache','cache_status':'hit'}
        except StateUnavailable:
            return parse_details(query),{'source':'rule','cache_status':'bypass','note':'redis_unavailable'}
        value=parse_details(query)
        try:self.state.set(key,value,RULE_TTL)
        except StateUnavailable:return value,{'source':'rule','cache_status':'write_skipped','note':'redis_unavailable'}
        return value,{'source':'rule','cache_status':'miss'}
