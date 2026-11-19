"""Validate all bytes/conflicts before additive restoration. No overwrite/delete."""
import argparse,json,sys,tarfile,tempfile,shutil,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.object_store import ObjectStore,settings
from bundle_common import safe,check_file,digest,validate_lifecycle,WORKERS,SCHEMA
from botocore.exceptions import ClientError


def unpack(bundle,staging,keep_objects=True):
    with tarfile.open(bundle,'r') as archive:
        members=archive.getmembers();names=[m.name for m in members]
        if len(names)!=len(set(names)):raise ValueError('duplicate archive member')
        for m in members:
            safe(m.name)
            if not m.isfile():raise ValueError('non-file archive member')
        manifest=json.load(archive.extractfile('bundle-manifest.json'))
        if manifest['schema_version']!=SCHEMA:raise ValueError('unsupported schema')
        validate_lifecycle(manifest['bucket']['lifecycle'])
        if manifest['bucket'].get('versioning') not in (None,'Suspended'):
            raise ValueError('versioned source requires version-history exporter; current-object export refused')
        entries=manifest['files']+manifest['objects']
        if len({r['path'] for r in entries})!=len(entries):raise ValueError('duplicate manifest path')
        if set(names)!={'bundle-manifest.json',*(r['path'] for r in entries)}:raise ValueError('manifest membership mismatch')
        by_name={m.name:m for m in members}
        for record in entries:
            if record['path'].startswith('objects/') and not keep_objects:
                h=hashlib.sha256();size=0
                with archive.extractfile(by_name[record['path']]) as source:
                    for block in iter(lambda:source.read(1024*1024),b''):
                        h.update(block);size+=len(block)
                if size!=record['size'] or h.hexdigest()!=record['sha256']:raise ValueError('object checksum mismatch')
                continue
            path=staging/str(safe(record['path']));path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as output:shutil.copyfileobj(archive.extractfile(by_name[record['path']]),output)
            check_file(path,record)
        version=(staging/'data/index/current').read_text().strip()
        if version!=manifest['catalog_version']:raise ValueError('current mismatch')
        if not (staging/'data/index'/str(safe(version))/'manifest.json').is_file():raise ValueError('published manifest missing')
        for record in manifest['objects']:
            if record['path']!='objects/'+str(safe(record['key'])) or not record['key'].startswith(('images/','runs/')):
                raise ValueError('invalid object mapping')
        return manifest


def preflight_files(target,staging,records):
    for rec in records:
        path=target/str(safe(rec['path']))
        # Refuse symlinked paths including parents.
        if any(p.is_symlink() for p in (path,*path.parents) if p==target or target in p.parents):raise ValueError('symlink destination')
        if path.exists():check_file(path,rec)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('bundle');parser.add_argument('--target',required=True)
    parser.add_argument('--env-file');parser.add_argument('--files-only',action='store_true');args=parser.parse_args()
    target=Path(args.target).resolve();target.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='import-',dir=target.parent) as temporary:
        staging=Path(temporary);manifest=unpack(args.bundle,staging,keep_objects=not args.files_only)
        preflight_files(target,staging,manifest['files'])
        skipped=0
        if not args.files_only:
            if not args.env_file:raise ValueError('--env-file required for objects')
            store=ObjectStore(settings(args.env_file));existing=store.list('') if bucket_exists(store) else {}
            def inspect(rec):
                if rec['key'] not in existing:return False
                body=store.get(rec['key'])
                if len(body)!=rec['size'] or hashlib.sha256(body).hexdigest()!=rec['sha256']:
                    raise ValueError('existing object mismatch: '+rec['key'])
                head=store.head(rec['key'])
                if head.get('Metadata',{})!=rec['metadata'] or head.get('ContentType')!=rec['content_type']:
                    raise ValueError('existing object metadata mismatch: '+rec['key'])
                return True
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:matches=list(pool.map(inspect,manifest['objects']))
            # Do not alter an existing non-upload lifecycle.
            try:rules=store.call('get_bucket_lifecycle_configuration').get('Rules',[])
            except Exception:
                rules=[]
                # Check the exact S3 error instead of accepting auth/network failures.
                if bucket_exists(store):
                    try:store.client.get_bucket_lifecycle_configuration(Bucket=store.bucket)
                    except ClientError as e:
                        if e.response['Error']['Code'] not in ('NoSuchLifecycleConfiguration','NoSuchLifecycle'):raise
            if rules:validate_lifecycle(rules)
            store.ensure_bucket()
            def restore(pair):
                rec,exists=pair
                if exists:return 1
                with (staging/rec['path']).open('rb') as body:
                    kwargs={'Key':rec['key'],'Body':body,'ContentType':rec['content_type'],
                            'Metadata':rec['metadata'],'IfNoneMatch':'*'}
                    if rec.get('cache_control'):kwargs['CacheControl']=rec['cache_control']
                    store.call('put_object',**kwargs)
                if hashlib.sha256(store.get(rec['key'])).hexdigest()!=rec['sha256']:raise ValueError('restored object checksum mismatch')
                return 0
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                for i,value in enumerate(pool.map(restore,zip(manifest['objects'],matches)),1):
                    skipped+=value
                    if i%2000==0:print('verified restored objects',i,flush=True)
            store.call('put_bucket_lifecycle_configuration',LifecycleConfiguration={'Rules':manifest['bucket']['lifecycle']})
        # current last; existing files never replaced, mismatches have already failed.
        for rec in sorted(manifest['files'],key=lambda r:r['path']=='data/index/current'):
            path=target/rec['path']
            if path.exists():continue
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as out, (staging/rec['path']).open('rb') as source:shutil.copyfileobj(source,out)
        print(json.dumps({'catalog_version':manifest['catalog_version'],'files':len(manifest['files']),
                         'objects':0 if args.files_only else len(manifest['objects']),'objects_skipped':skipped,'files_only':args.files_only}))


def bucket_exists(store):
    try:store.client.head_bucket(Bucket=store.bucket);return True
    except ClientError as e:
        if e.response['ResponseMetadata']['HTTPStatusCode']==404:return False
        raise


if __name__=='__main__':main()
