import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from api_gateway.persona_presentation import presented_personas

ROOT=Path(__file__).resolve().parents[1]


class PersonaPresentationTests(unittest.TestCase):
    def test_display_change_does_not_change_scoring_registry(self):
        path=ROOT/'persona/persona_registry.json'
        before=path.read_bytes();registry=json.loads(before);snapshot=copy.deepcopy(registry)
        result=presented_personas(registry)
        self.assertEqual(registry,snapshot)
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),hashlib.sha256(before).digest())
        self.assertEqual([p['key'] for p in result],[p['key'] for p in registry['personas']])
        for a,b in zip(registry['personas'],result):
            self.assertEqual({k:v for k,v in a.items() if k not in ('name','description')},
                             {k:v for k,v in b.items() if k not in ('name','description')})
        self.assertEqual(next(p for p in result if p['key']=='quality')['name'],'소재·가격 선호형')

    def test_unknown_keys_and_scoring_fields_cannot_be_overridden(self):
        registry={'personas':[{'key':'sample','name':'old','description':'old','rules':[{'id':'kept'}]}]}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'labels.json';path.write_text(json.dumps({'sample':{'name':'new','description':None,'rules':[]},'invented':{'name':'bad'}}))
            result=presented_personas(registry,path)
            self.assertEqual(result,[{'key':'sample','name':'new','description':'old','rules':[{'id':'kept'}]}])
            path.write_text('not-json')
            self.assertEqual(presented_personas(registry,path),registry['personas'])
            path.write_text('[]')
            self.assertEqual(presented_personas(registry,path),registry['personas'])


if __name__=='__main__':unittest.main()
