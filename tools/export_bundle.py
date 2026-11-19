"""Logical S3 export plus allowlisted untracked source and published files."""
import argparse,json,sys,tarfile,tempfile,hashlib
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from dotenv import dotenv_values
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.object_store import ObjectStore,settings
from api_gateway.admin_reports import report
from bundle_common import digest,safe,file_record,write_json,validate_lifecycle,WORKERS,SCHEMA

ROOT=Path(__file__).resolve().parents[1]
CODE_DIRS=('api_gateway','common','ct_pipeline','dashboard','data_pipeline','evaluation','frontend','infra','persona','rec_models','search_engine','simulator','tests','tools','docs')
SUFFIXES={'.py','.ts','.tsx','.css','.html','.json','.jsonl','.md','.txt','.sh','.ps1','.yml','.yaml','.conf'}
EXCLUDED={'node_modules','dist','__pycache__','reports','.git','.venv'}


def sources(root):
    result=set()
    for folder in CODE_DIRS:
        for p in (root/folder).rglob('*'):
            relative=p.relative_to(root)
            if not p.is_file() or any(x in EXCLUDED for x in relative.parts) or p.name=='.env':continue
            if p.suffix in SUFFIXES or p.name.endswith('Dockerfile') or p.name in ('.dockerignore','.env.example'):result.add(p)
    for pattern in ('*.md','requirements*.txt','docker-compose*.yml','.dockerignore','.gitignore','.env.example'):
        result.update(p for p in root.glob(pattern) if p.is_file())
    version=(root/'data/index/current').read_text().strip()
    safe(version)
    result.add(root/'data/index/current')
    result.update(p for p in (root/'data/index'/version).rglob('*') if p.is_file())
    result.update((root/'data/processed').glob('*.parquet'))
    for kind in ('recommendation','ab'):
        try:r=report(root/'evaluation/reports',kind)
        except FileNotFoundError:continue
        folder=root/'evaluation/reports'/r['run_id']
        names=('metadata','ab') if kind=='ab' else ('metadata','recommendation','outfit','search','latency','ai_calls')
        result.update(folder/(n+'.json') for n in names)
    required={root/'infra/minio.Dockerfile',*(root/folder/'Dockerfile' for folder in
              ('api_gateway','rec_models','search_engine','frontend','dashboard','ct_pipeline','simulator','data_pipeline'))}
    if not required<=result:raise ValueError('incomplete Docker build contexts')
    return version,sorted(result)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('output');args=parser.parse_args()
    target=Path(args.output).resolve()
    if target.exists():raise ValueError('output exists; use a new bundle path')
    target.parent.mkdir(parents=True,exist_ok=True)
    store=ObjectStore(settings());version,files=sources(ROOT)
    original={str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for p in files}
    private=[v.encode() for k,v in dotenv_values(ROOT/'.env').items() if v and len(v)>8 and any(s in k for s in ('KEY','TOKEN','PASSWORD','SECRET'))]
    if any(any(value in p.read_bytes() for value in private) for p in files):raise ValueError('secret detected in export source')
    listing=store.list('')
    selected={k:v for k,v in listing.items() if k.startswith(('images/','runs/'))}
    rules=store.call('get_bucket_lifecycle_configuration').get('Rules',[]);validate_lifecycle(rules)
    # Source bucket is private; access policy/ACL are deliberately not copied.
    manifest={'schema_version':SCHEMA,'created_utc':datetime.now(timezone.utc).isoformat(),
              'catalog_version':version,'redis':'fresh namespace; user preferences/events/bandit/cache NOT migrated',
              'excluded_objects':{'uploads':sum(k.startswith('uploads/') for k in listing)},
              'bucket':{'source_name':store.bucket,'lifecycle':rules,'versioning':store.call('get_bucket_versioning').get('Status'),
                        'access':'private; no source ACL/policy copied'},
              'files':[],'objects':[]}
    with tempfile.TemporaryDirectory(prefix='bundle-',dir=target.parent) as temporary:
        staging=Path(temporary)
        def download(key):
            safe(key);path=staging/'objects'/key;path.parent.mkdir(parents=True,exist_ok=True)
            r=store.call('get_object',Key=key)
            with path.open('xb') as out:
                try:
                    for block in iter(lambda:r['Body'].read(1024*1024),b''):out.write(block)
                finally:r['Body'].close()
            rec=file_record(path,'objects/'+key)
            rec.update(key=key,content_type=r.get('ContentType','application/octet-stream'),metadata=r.get('Metadata',{}))
            if r.get('CacheControl'):rec['cache_control']=r['CacheControl']
            return rec
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for index,entry in enumerate(pool.map(download,sorted(selected)),1):
                manifest['objects'].append(entry)
                if index%2000==0:print('exported objects',index,flush=True)
        again=store.list('')
        signature=lambda data:{k:(v['Size'],v['ETag']) for k,v in data.items() if k.startswith(('images/','runs/'))}
        if signature(listing)!=signature(again):raise ValueError('source objects changed during export')
        if any(digest(ROOT/p)!=h for p,h in original.items()):raise ValueError('source files changed during export')
        manifest['files']=[file_record(p,str(p.relative_to(ROOT)).replace('\\','/')) for p in files]
        write_json(staging/'bundle-manifest.json',manifest)
        partial=target.with_suffix(target.suffix+'.partial')
        with tarfile.open(partial,'x') as archive:
            archive.add(staging/'bundle-manifest.json',arcname='bundle-manifest.json',recursive=False)
            for p in files:archive.add(p,arcname=str(p.relative_to(ROOT)).replace('\\','/'),recursive=False)
            for entry in manifest['objects']:archive.add(staging/entry['path'],arcname=entry['path'],recursive=False)
        partial.rename(target)
    write_json(target.with_suffix(target.suffix+'.json'),{'bundle':target.name,'bytes':target.stat().st_size,
        'sha256':digest(target),'catalog_version':version,'files':len(files),'objects':len(selected)})
    target.with_suffix(target.suffix+'.sha256').write_text(digest(target)+'  '+target.name+'\n',encoding='ascii')
    print(json.dumps({'bundle':str(target),'files':len(files),'objects':len(selected),'bytes':target.stat().st_size}))


if __name__=='__main__':main()
