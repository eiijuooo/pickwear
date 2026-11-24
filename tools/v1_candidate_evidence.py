"""Compact summaries and role-image/source hashes; never reads runtime secrets."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/v1-candidate-validation-20261124'
sys.path.insert(0,str(ROOT))
from evaluation.request_accounting import fallback_flags


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def write(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def lines(path):return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def distribution(values):
    if not values:return {'n':0}
    return {'n':len(values),'p50_ms':float(np.percentile(values,50)),
            'p95_ms':float(np.percentile(values,95)),'max_ms':max(values)}


def performance():
    result={}
    for label in ('baseline','fixed'):
        measured=read(OUT/f'perf-{label}/latency.json');extra=read(OUT/f'perf-{label}/extra.json')
        concurrent=read(OUT/f'concurrent-{label}/concurrent.json');groups={}
        for name,v in measured['conditions'].items():
            rows=v['samples'];groups[name]={k:v.get(k) for k in ('p50_ms','p95_ms','max_ms','target','status','accounting','cache')}
            groups[name].update(n=len(rows),http_503=sum(r['status']==503 for r in rows),
                fallback=sum(r['fallback_flags']['fallback'] for r in rows))
        data={'standard':groups,'cold_first':extra['cold_first'],
              'extra':{k:v['summary'] for k,v in extra.items() if k!='cold_first'},
              'concurrent':{k:v['summary'] for k,v in concurrent.items()},'redis':{}}
        request_ids={r['response_request_id'] for values in concurrent.values() for r in values['samples']}
        for role in ('api-gateway','search-engine','rec-models'):
            rows=lines(OUT/f'{label}-perf-{role}-redis.jsonl')
            overlap=[r for r in rows if r['request_id'] in request_ids]
            data['redis'][role]={'all_batches':len(rows),'errors':sum(bool(r.get('error_type')) for r in rows),
                'concurrent':{'batches':len(overlap),'errors':sum(bool(r.get('error_type')) for r in overlap),
                'wait':distribution([r['io_lock_wait_ms'] for r in overlap if 'io_lock_wait_ms' in r]),
                'io':distribution([r['redis_execute_wall_ms'] for r in overlap if 'redis_execute_wall_ms' in r]),
                'total':distribution([r['wall_ms'] for r in overlap])},
                'first_errors':[{k:r.get(k) for k in ('request_id','commands','reason','pending','cooldown_ms','wall_ms')}
                                for r in rows if r.get('error_type')][:5]}
        stages={}
        for name,v in measured['conditions'].items():
            stage_values={}
            for row in v['samples']:
                for stage in row['trace']:
                    key=str(stage.get('service','gateway'))+':'+stage['stage']
                    if isinstance(stage.get('ms'),(int,float)):stage_values.setdefault(key,[]).append(stage['ms'])
            stages[name]={k:distribution(v) for k,v in stage_values.items()}
        data['stages']=stages;data['ai']=read(OUT/f'perf-{label}/metadata.json')
        result[label]=data
    write(OUT/'performance-comparison.json',result)
    print(json.dumps({label:{'standard':{k:round(v['p95_ms'],2) for k,v in r['standard'].items()},
                            'concurrent':r['concurrent']} for label,r in result.items()},ensure_ascii=False))


def images():
    # source_sha in original build records is the BASE checkout, not a claim that
    # uncommitted files were absent. Verify image bytes against the final worktree.
    code="""import json,hashlib,pathlib
root=pathlib.Path('/app'); files=[]
for name in ['common','api_gateway','search_engine','rec_models','ct_pipeline','simulator','evaluation']:
 files.extend(p for p in (root/name).rglob('*') if p.is_file() and p.suffix in ('.py','.jsonl'))
files.extend([root/'persona/persona_registry.json',root/'infra/railway/runtime.py'])
print(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}))
"""
    result={}
    for label in ('baseline','fixed'):
        record=read(OUT/f'images-{label}.json');root=OUT/'baseline-source' if label=='baseline' else ROOT
        image_rows={}
        for role,r in record['roles'].items():
            if role=='frontend':
                raw=subprocess.check_output(['docker','run','--rm','--network','none','--entrypoint','sh',r['id'],'-c',
                    r'find /usr/share/nginx/html /etc/nginx/railway.conf.template /usr/local/bin/railway-frontend -type f -exec sha256sum {} \;'],text=True)
                values={line.split('  ',1)[1]:line.split('  ',1)[0] for line in raw.strip().splitlines()}
                image_rows[role]={'image':r['id'],'files':values};continue
            raw=subprocess.check_output(['docker','run','--rm','--network','none','--entrypoint','python',r['id'],'-c',code],text=True)
            hashes=json.loads(raw)
            mismatches=[name for name,sha in hashes.items() if not (root/name).is_file() or digest(root/name)!=sha]
            assert not mismatches,(role,mismatches)
            image_rows[role]={'image':r['id'],'files':hashes,'matches_source_tree':True}
        result[label]={'base_checkout_sha':record['source_sha'],'roles':image_rows}
    write(OUT/'image-source-content.json',result)
    print('all backend role image bytes match their specified source trees, including CT')


if __name__=='__main__':{'performance':performance,'images':images}[sys.argv[1]]()
