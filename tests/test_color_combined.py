"""Success/failure injection for negation; not provider or image quality evidence."""
import base64
from pathlib import Path
import unittest
from unittest.mock import patch
import time
from common.ai_policy import request_policy,AIPolicy
from common.ai_gateway import Gateway,AIUnavailable
from common.catalog import Catalog
from search_engine.engine import SearchEngine
from tests.test_ai_gateway import Ledger,CONFIG

ROOT=Path(__file__).resolve().parents[1]


class CombinedColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=Catalog(ROOT/'tmp/v1-demo-candidate-20261126/state')
        cls.photo=base64.b64encode((ROOT/'output/railway-demo-20261204/테스트 바지.png').read_bytes()).decode()
    def test_both_success_and_photo_only_keep_exclusion(self):
        for fail in (False,True):
            def provider(kind,*args):
                if fail and kind in ('embed_text','generate'):raise AIUnavailable('injected_failure')
                if kind=='generate':return {'conditions':[{'field':'fit','value':'over'}],'unresolved':[]}
                return self.catalog.matrix[self.catalog.positions['5339819']].tolist()
            ledger=Ledger();gateway=Gateway(ledger,CONFIG,provider)
            policy=AIPolicy('negative-'+str(fail),frozenset(('A3','A4')),time.time()+5,3)
            with patch('socket.getaddrinfo',side_effect=AssertionError('network forbidden')),request_policy(policy):
                r=SearchEngine(self.catalog,ai=gateway,ai_disabled=False).search({'query':'카키는 빼고 몸에 달라붙지 않고 넉넉하게 입을 바지 6만원 이하',
                    'image_base64':self.photo,'top_k':30,'preference_mode':'style_v2','target_audience':'men'})
            q4=next(t for t in r['trace'] if t['stage']=='Q4')
            self.assertEqual(q4['vector_inputs'],['image'] if fail else ['text','image'])
            self.assertEqual(r['parsed_query']['colors'],[])
            self.assertTrue(r['results'])
            self.assertTrue(all(x['color']!='khaki' and x['price']<=60000 and x['category_l1']=='pants' for x in r['results']))
            self.assertEqual(r['parsed_query']['fit'],None if fail else 'over')
            gateway.close()
