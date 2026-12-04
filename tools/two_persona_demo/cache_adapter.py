"""Exact, unexpired live provider caches; never invent vectors or model results."""
import hashlib
import time
from jsonschema import validate
from common.ai_gateway import AIUnavailable,image_input
from common.ai_policy import CURRENT
from .paths import OUT,read


class CachedOnlyAI:
    embedding_source='cache'
    def __init__(self):
        self.rows=[read(p) for p in sorted((OUT/'cache').glob('*.json')) if '-attempt' not in p.name]
        self.data=self.rows[0]
        assert all(r['model']=='gemini-embedding-2' and r['dimension']==768 for r in self.rows)

    def value(self,row,key,kind):
        p=CURRENT.get();v=row['cache'][key]
        if not v['value'] or v['expires_epoch']<=time.time():raise AIUnavailable('success_cache_absent_or_expired')
        if p:p.records.append({'point':'A4' if kind=='generate' else 'A3','kind':kind,'status':'cache',
                              'provider_calls':0,'scope':'exact_unexpired_Railway_success_cache'})
        return v['value']

    def embed_text(self,text):
        for r in self.rows:
            if text==r['query']:return self.value(r,'text','embed_text')
        raise AIUnavailable('success_cache_absent')

    def embed_image(self,image):
        h=hashlib.sha256(image_input(image)).hexdigest()
        for r in self.rows:
            if h==r['image_hash']:return self.value(r,'image','embed_image')
        raise AIUnavailable('success_cache_absent')

    def complete_json(self,prompt,schema):
        for r in self.rows:
            if (prompt,schema)==(r['prompt'],r['schema']):
                value=self.value(r,'intent','generate')['value'];validate(value,schema);return value
        raise AIUnavailable('success_cache_absent')
