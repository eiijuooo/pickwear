"""Finalize an interrupted checkpoint; missing MinIO image gets an explicit rootfs derivative."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from v1_recovery_common import run, dpapi, private_write, digest, write_json, verify_snapshot

ROOT = Path(__file__).resolve().parents[1]


def tar_hashes(path):
    with tarfile.open(path) as tar:
        return {m.name: hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in tar if m.isfile()}


def reusable_minio(prior, container):
    recorded = prior['services']['minio']
    for key, actual in (('container_id', container['Id']), ('image_id', container['Image']),
                        ('started_at', container['State']['StartedAt'])):
        if recorded[key] != actual:
            raise ValueError('MinIO checkpoint identity changed; cannot reuse derivative')
    return recorded.get('recovery_image_id', recorded['image_id'])


def finish(destination, reuse_minio_checkpoint=None):
    destination = Path(destination).resolve()
    if not destination.is_relative_to(ROOT / 'data/recovery') or (destination/'recovery_manifest.json').exists():
        raise ValueError('only an unfinished local checkpoint may be finalized')
    records = json.loads(dpapi((destination/'containers.inspect.dpapi').read_bytes(), True))
    containers = {c['Config']['Labels']['com.docker.compose.service']:c for c in records}
    frozen = json.loads(dpapi((destination/'compose.frozen.dpapi').read_bytes(), True))
    prior = verify_snapshot(reuse_minio_checkpoint) if reuse_minio_checkpoint else None
    image_records, replacements = [], {}
    for role, container in containers.items():
        result = subprocess.run(['docker','image','inspect',container['Image']],capture_output=True)
        if result.returncode:
            if role != 'minio': raise ValueError('non-MinIO runtime image missing; manual investigation required')
            if prior is not None:
                replacement = reusable_minio(prior, container)
                image_records.extend(json.loads(run(['docker','image','inspect',replacement])))
                frozen['services'][role]['image'] = replacement
                replacements[role] = {'original_image_id': container['Image'], 'recovery_image_id': replacement,
                    'reason': 'original image missing; existing verified checkpoint derivative reused',
                    'source_checkpoint': str(reuse_minio_checkpoint), 'same_original_image_id': False,
                    'runtime_recovery_tested': False, 'new_export_or_import': False}
                continue
            rootfs = destination/'minio-running-rootfs.tar'
            if rootfs.exists(): raise FileExistsError('rootfs checkpoint already exists; inspect before resuming')
            run(['docker','export','--output',str(rootfs),container['Id']])
            # Import does not execute the image or touch the /data volume; Env is not embedded.
            replacement = run(['docker','import',str(rootfs),'pickwear-v1-recovery-minio:20261119']).decode().strip()
            image_records.extend(json.loads(run(['docker','image','inspect',replacement])))
            frozen['services'][role]['image'] = replacement
            replacements[role] = {'original_image_id':container['Image'],'recovery_image_id':replacement,
                'reason':'original image missing from local image store',
                'method':'docker export running rootfs (mounted volume excluded), then import without credentials',
                'same_original_image_id':False,'runtime_recovery_tested':False}
        else:
            image_records.extend(json.loads(result.stdout))
    private_write(destination/'compose.recovery.dpapi',json.dumps(frozen).encode())
    private_write(destination/'images.inspect.dpapi',json.dumps(image_records).encode())
    ids=list(dict.fromkeys(i['Id'] for i in image_records))
    archive=destination/'v1-images.tar'
    if archive.exists(): raise FileExistsError('image archive exists; do not overwrite')
    run(['docker','image','save','--output',str(archive),*ids])
    private_write(destination/'workspace-git-status.dpapi',run(['git','status','--porcelain=v1','--untracked-files=all']))
    workspace = tar_hashes(destination/'workspace-mixed-evidence.tar')
    runtime = {}
    for role in containers:
        path=destination/(role+'-runtime-source.tar')
        if not path.exists(): continue
        hashes=tar_hashes(path)
        runtime[role]={'files':hashes,'host_matches':[],'host_differs':[],'host_missing':[]}
        for name,sha in hashes.items():
            host=ROOT/name
            field='host_missing' if not host.is_file() else 'host_matches' if digest(host)==sha else 'host_differs'
            runtime[role][field].append(name)
    frontend_hashes={p.relative_to(destination/'frontend-running').as_posix():digest(p)
        for p in (destination/'frontend-running').rglob('*') if p.is_file()}
    current=(destination/'catalog/index/current').read_bytes()
    env=dpapi((destination/'.env.dpapi').read_bytes(),True)
    manifest={'schema_version':1,'baseline':destination.name,'captured_at':datetime.now(timezone.utc).isoformat(),
        'scope':'running role images/sources; workspace archive captured before final documentation, per-file hashes authoritative',
        'project':'pickwear','git_commit':run(['git','rev-parse','HEAD']).decode().strip(),'catalog_version':current.decode().strip(),
        'current_sha256':hashlib.sha256(current).hexdigest(),'registry_sha256':digest(destination/'operating-registry.json'),
        'env_sha256':hashlib.sha256(env).hexdigest(),'private_encryption':'DPAPI CurrentUser; original Windows user/machine required',
        'services':{role:{'container_id':c['Id'],'image_id':c['Image'],
            'recovery_image_id':frozen['services'][role]['image'],'started_at':c['State']['StartedAt'],
            'restart_count':c['RestartCount'],'mounts':frozen['services'][role]['volumes']} for role,c in containers.items()},
        'image_sizes':{i['Id']:i['Size'] for i in image_records},'image_replacements':replacements,
        'workspace_source_hashes':workspace,'runtime_source_comparison':runtime,
        'frontend_running_hashes':frontend_hashes,'host_dist_matches_running':all((ROOT/'frontend/dist'/n).is_file()
            and digest(ROOT/'frontend/dist'/n)==v for n,v in frontend_hashes.items()),
        'restore_executed':False,'restore_rehearsal_completed':False,'redis_state_snapshot':False,'minio_objects_copied':False,
        'files':{p.relative_to(destination).as_posix():{'sha256':digest(p),'bytes':p.stat().st_size}
                 for p in sorted(destination.rglob('*')) if p.is_file()}}
    if (ROOT/'.env').read_bytes()!=env or (ROOT/'data/index/current').read_bytes()!=current:
        raise ValueError('protected input changed during capture')
    write_json(destination/'recovery_manifest.json',manifest)
    print(json.dumps({'snapshot':str(destination),'image_count':len(ids),'missing_original_recovered_as_rootfs':list(replacements),
        'host_dist_matches_running':manifest['host_dist_matches_running'],
        'runtime_host_differences':{r:len(v['host_differs']) for r,v in runtime.items()},'restore_executed':False}))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('destination',type=Path)
    parser.add_argument('--reuse-minio-checkpoint', type=Path)
    args = parser.parse_args()
    finish(args.destination, args.reuse_minio_checkpoint)
