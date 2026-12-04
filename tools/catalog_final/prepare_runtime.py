"""Copy exact demo inputs and READ current successful caches. Never renew TTL."""
import hashlib
import secrets
import shutil
from common import ai_gateway as ai
from search_engine.query_parser import parse_details
from search_engine.intent import request_contract
from tools.two_persona_demo.cache_read import CODE
from tools.two_persona_demo.paths import CASES
from tools.railway_quality.paths import remote
from .paths import ROOT, OUT, read, save, sha


def main():
    original = ROOT/'output/two-persona-demo-20261203'
    save(OUT/'cases.json', CASES)
    (OUT/'references').mkdir(exist_ok=True)
    (OUT/'cache').mkdir(exist_ok=True)
    (OUT/'images').mkdir(exist_ok=True)
    for path in (original/'images').glob('*'):
        target = OUT/'images'/path.name
        if not target.exists(): shutil.copy2(path,target)
    runtime = ROOT/'tmp/member-mobile-runtime/catalog-final-20261203'
    runtime.mkdir(exist_ok=True)
    credentials = runtime/'accounts.env'
    if not credentials.exists():
        credentials.write_text(''.join(f'{key.upper()}_USERNAME=final_{key}_'+secrets.token_hex(3)+'\n'+
            f'{key.upper()}_PASSWORD='+secrets.token_urlsafe(24)+'\n' for key in CASES), encoding='utf8')
    baseline = read(OUT/'operating-baseline.json')
    instance = baseline['services']['search-engine']['row']['instance']
    evidence = []
    for name, case in CASES.items():
        source = original/'references'/case['file']; target = OUT/'references'/case['file']
        shutil.copy2(source,target)
        prompt,schema = request_contract(parse_details(case['query'])[0])
        request = {'name': name, 'image_hash': hashlib.sha256(ai.image_input(target.read_bytes())).hexdigest(),
            'query': case['query'], 'prompt': prompt, 'schema': schema, 'allow_one': False}
        result = remote(instance, 'INPUT='+repr(request)+'\n'+CODE)
        assert result['attempt']['provider_calls'] == 0
        save(OUT/'cache'/(name+'.json'),result)
        evidence.append({'case':name, 'input_sha256':sha(target), 'original_sha256':sha(source),
            'model':result['model'], 'generation_model':result['generation_model'],
            'dimension':result['dimension'], 'used':result['used'],
            'cache':{k:{x:v[x] for x in ('ttl_at_read','observed_epoch','expires_epoch')}
                | {'success':bool(v['value'])} for k,v in result['cache'].items()}, 'provider_calls':0})
    save(OUT/'cache-evidence.json',evidence)
    print([{r['case']:{k:v['success'] for k,v in r['cache'].items()}} for r in evidence])


if __name__ == '__main__': main()
