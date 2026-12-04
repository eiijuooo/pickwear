"""Exact successful live cache copies only; every cache miss fails closed."""
import hashlib
import os
from pathlib import Path
import time
from common.ai_gateway import AIUnavailable,image_input
from common.ai_policy import CURRENT
from .paths import ROOT,OUT,QUERY,read


class CachedOnlyAI:
    embedding_source='cache'
    def __init__(self):
        file=Path(os.environ.get('MEMBER_CACHE_FILE',str(OUT/'live-cache-copy.json'))).resolve()
        assert (ROOT/'output').resolve() in file.parents
        self.data=read(file)
        assert self.data['model']=='gemini-embedding-2' and self.data['dimension']==768

    def get(self,key,kind):
        policy=CURRENT.get()
        if policy and ('A4' if kind=='generate' else 'A3') not in policy.allowed:
            raise AIUnavailable('ai_not_allowed')
        row=self.data['cache'][key]
        if not row['value'] or row['expires_epoch']<=time.time():raise AIUnavailable('ai_not_allowed')
        if policy:policy.records.append({'point':'A4' if kind=='generate' else 'A3','kind':kind,'status':'cache',
            'provider_calls':0,'validation_ms':0,'scope':'readonly_live_success_cache_copy'})
        return row['value']

    def embed_image(self,image):
        # Validation normalizes to bytes; accept the exact original image only.
        from .paths import PHOTO
        if hashlib.sha256(image_input(image)).digest()!=hashlib.sha256(image_input(PHOTO.read_bytes())).digest():
            raise AIUnavailable('ai_not_allowed')
        return self.get('image','embed_image')

    def embed_text(self,query):
        if query!=QUERY:raise AIUnavailable('ai_not_allowed')
        return self.get('text','embed_text')

    def complete_json(self,prompt,schema):
        from search_engine.query_parser import parse_details
        from search_engine.intent import request_contract
        parsed,_=parse_details(QUERY)
        if (prompt,schema)!=request_contract(parsed):raise AIUnavailable('ai_not_allowed')
        cached=self.get('intent','generate')
        # ai_gateway's stored envelope is not its public complete_json result.
        value=cached['value']
        from jsonschema import validate
        validate(value,schema)
        return value
