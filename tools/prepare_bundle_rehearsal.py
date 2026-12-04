"""Prepare an isolated, image-pinned rehearsal; never applies production restore."""
import argparse, hashlib, json, re, secrets, shutil, subprocess, tarfile
from pathlib import Path
from bundle_common import digest, safe, check_file
ROOT=Path(__file__).resolve().parents[1]
PROJECT='pw-v1-parallel-rehearsal-20261120'
MINIO='sha256:a8b02251e20a982f712f44c3289ca553d5a2c749b89e25cf1d2db1531fe2e6ce'
PORTS={'frontend':(19300,3000),'dashboard':(19501,8501),'api-gateway':(19000,8000),'search-engine':(19002,8002),'minio':(19090,9000)}

def docker(*args):
    return json.loads(subprocess.check_output(['docker',*args],text=True,encoding='utf-8'))

def prepare(bundle,target):
    if target.exists():raise ValueError('use a new empty directory')
    side=json.loads(bundle.with_suffix(bundle.suffix+'.json').read_text())
    if digest(bundle)!=side['sha256']:raise ValueError('bundle checksum')
    with tarfile.open(bundle) as tar:
        manifest=json.load(tar.extractfile('bundle-manifest.json'))
        records=manifest['files']
        names=[m.name for m in tar.getmembers()]
        if len(names)!=len(set(names)):raise ValueError('duplicate member')
        for m in tar.getmembers():
            safe(m.name)
            if not m.isfile():raise ValueError('non-file')
        if set(names)!={'bundle-manifest.json',*(r['path'] for r in records+manifest['objects'])}:raise ValueError('membership')
        target.mkdir(parents=True)
        for rec in records:
            out=target/str(safe(rec['path']));out.parent.mkdir(parents=True,exist_ok=True)
            with out.open('xb') as f:shutil.copyfileobj(tar.extractfile(rec['path']),f)
            check_file(out,rec)
    env={'APP_NAME':'Pickwear','AI_DISABLED':'1','CT_RUN_EVAL':'0','CT_INTERVAL_SEC':'60',
         'OBJECT_STORE_ENDPOINT':'http://minio:9000','OBJECT_STORE_BUCKET':manifest['bucket']['source_name'],
         'OBJECT_STORE_ACCESS_KEY':'rehearsal','OBJECT_STORE_SECRET_KEY':secrets.token_hex(24),
         'ADMIN_TOKEN':secrets.token_hex(24)}
    (target/'.env').write_text(''.join(f'{k}={v}\n' for k,v in env.items()),encoding='utf-8')
    config=json.loads(subprocess.check_output(['docker','compose','--env-file',str(target/'.env'),'-f',str(target/'docker-compose.yml'),'config','--format','json'],text=True,encoding='utf-8'))
    config['name']=PROJECT;config['services'].pop('data-pipeline',None)
    config['volumes']={'redis_data':{},'minio_data':{}}
    config['networks']={'default':{}}
    observed={}
    for role,s in config['services'].items():
        prod=docker('inspect',f'pickwear-{role}-1')[0]
        observed[role]={'image':prod['Image'],'started_at':prod['State']['StartedAt'],
                        'mounts':[{k:m.get(k) for k in ('Type','Name','Source','Destination','RW')} for m in prod['Mounts']]}
        s.pop('build',None);s['image']=MINIO if role=='minio' else prod['Image']
        if role in ('api-gateway','search-engine','ct-pipeline'):
            s['image']=docker('image','inspect','pickwear-'+role+':latest')[0]['Id']
        s['restart']='no';s.pop('ports',None)
        if role in PORTS:
            host,inside=PORTS[role];s['ports']=[f'127.0.0.1:{host}:{inside}']
        if role=='minio':
            s['entrypoint']=prod['Config']['Entrypoint'];s['command']=prod['Config']['Cmd']
        for k,v in s.get('environment',{}).items():
            if k in ('MINIO_ROOT_USER','MINIO_ROOT_PASSWORD','ADMIN_TOKEN'):
                name={'MINIO_ROOT_USER':'OBJECT_STORE_ACCESS_KEY','MINIO_ROOT_PASSWORD':'OBJECT_STORE_SECRET_KEY'}.get(k,k)
                s['environment'][k]='${'+name+'}'
            elif k=='AI_DISABLED':s['environment'][k]='1'
            elif k=='CT_RUN_EVAL':s['environment'][k]='0'
            elif isinstance(v,str) and '${' in v:
                var=re.match(r'\$\{([^}:?]+)(?::[-?]([^}]*))?\}',v)
                name,default=var.groups()
                s['environment'][k]=v if name in env else str(default or '')
        # Relative mounts resolve inside extracted target, never original workspace.
        for mount in s.get('volumes',[]):
            source=mount['source']
            if mount['type']=='volume':
                if source not in ('minio_data','redis_data'):raise ValueError('unexpected volume')
            elif not Path(source).resolve().is_relative_to(target):raise ValueError('outside target mount')
        if role=='simulator':(target/'data/runtime/simulator').mkdir(parents=True,exist_ok=True)
    (target/'rehearsal.compose.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    info={'project':PROJECT,'bundle':str(bundle),'sha256':side['sha256'],'files_verified':len(records),
          'objects_total_manifest':len(manifest['objects']),'object_bytes_rechecked':False,
          'production_before':observed,'images':{k:v['image'] for k,v in config['services'].items()},
          'minio_entrypoint':config['services']['minio']['entrypoint'],'minio_command':config['services']['minio']['command'],
          'lifecycle':{'start':['up','-d','--wait','--wait-timeout','150'],'stop':['stop'],
                       'safe_restart':'stop then up --wait with the same explicit compose/env/project; never down -v',
                       'readiness_probe':'http://127.0.0.1:19300/health',
                       'static_html_is_not_backend_readiness':True}}
    (target/'rehearsal-info.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    print(json.dumps({'project':PROJECT,'files':len(records),'target':str(target)}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('bundle',type=Path);p.add_argument('target',type=Path);a=p.parse_args()
    prepare(a.bundle.resolve(),a.target.resolve())
