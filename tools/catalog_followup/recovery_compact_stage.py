"""Lossless release transport after snapshot failure; no runtime policy changes."""
import hashlib
import io
import json
import lzma
import shutil
import tarfile
import time
from .recovery_deploy import STAGE as ORIGINAL,digest_files,update_manifest
from .railway_release import DEST,read,save,sha,ROOT

COMPACT=ORIGINAL.with_name('approved-backend-compact')


def main():
    assert not COMPACT.exists();COMPACT.mkdir()
    inventory=read(DEST/'transfer-inventory.json');source=read(DEST/'release-source.json')
    for name in source['files']:
        p=COMPACT/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ORIGINAL/name,p)
    docker=COMPACT/'infra/railway/backend-quality.Dockerfile'
    docker.write_text(docker.read_text().replace('COPY release-data ./release-data',
        'COPY release-data-bundle.xz /tmp/release-data-bundle.xz\n'
        'RUN python -c "import tarfile; t=tarfile.open(\'/tmp/release-data-bundle.xz\',\'r:xz\'); t.extractall(\'/app\',filter=\'data\'); t.close()" && rm /tmp/release-data-bundle.xz'))
    ignore=COMPACT/'.dockerignore';ignore.write_text(ignore.read_text()+'\n!release-data-bundle.xz\n')
    files={n:sha(COMPACT/n) for n in source['files']}
    source.update(files=dict(files),source_bundle_sha256=digest_files(files),
        previous_transport_source_sha256=source['source_bundle_sha256'],
        build_change='lossless tar.xz extraction only; same published data and application files')
    source_bytes=(json.dumps(source,ensure_ascii=False,indent=2)+'\n').encode()
    runtime={k:v for k,v in inventory['files'].items() if k!='.dockerignore'}
    runtime.update(files);runtime['release-data/source-manifest.json']=hashlib.sha256(source_bytes).hexdigest()
    archive=COMPACT/'release-data-bundle.xz';start=time.monotonic()
    # Related vector files are adjacent, so the dictionary deduplicates their unchanged bytes.
    names=sorted((n for n in runtime if n.startswith('release-data/')),key=lambda n:(n.rsplit('/',1)[-1],n))
    with lzma.open(archive,'wb',format=lzma.FORMAT_XZ,filters=[{'id':lzma.FILTER_LZMA2,'preset':6,'dict_size':64*1024*1024}]) as f:
        with tarfile.open(fileobj=f,mode='w|') as tar:
            for name in names:
                if name=='release-data/source-manifest.json':
                    info=tarfile.TarInfo(name);info.size=len(source_bytes);info.mode=0o644;tar.addfile(info,io.BytesIO(source_bytes))
                else:tar.add(ORIGINAL/name,arcname=name,recursive=False)
    actual={}
    with tarfile.open(archive,'r:xz') as tar:
        for info in tar:
            assert info.isfile() and '..' not in info.name and not info.name.startswith('/')
            actual[info.name]=hashlib.sha256(tar.extractfile(info).read()).hexdigest()
    assert actual=={n:runtime[n] for n in names}
    files['release-data-bundle.xz']=sha(archive)
    assert {p.relative_to(COMPACT).as_posix():sha(p) for p in COMPACT.rglob('*') if p.is_file()}==files
    archive_dir=DEST/'first-transfer-preserved';archive_dir.mkdir()
    for name in ('transfer-inventory.json','release-source.json','build-rec-models.json'):
        (DEST/name).rename(archive_dir/name)
    save(DEST/'release-source.json',source)
    save(DEST/'transfer-inventory.json',{**inventory,'files':files,'runtime_files':runtime,
        'source_bundle_sha256':source['source_bundle_sha256'],'compressed_payload_sha256':sha(archive),
        'compressed_payload_bytes':archive.stat().st_size,'all_publication_artifact_bytes_unchanged':True,
        'packaging_seconds':time.monotonic()-start})
    manifest=read(DEST/'release-manifest.json');manifest.update(source_bundle_sha256=source['source_bundle_sha256'],
        state='snapshot_failed_compact_transport_prepared',failed_deployment='cfdc6059-afd8-4e5a-be18-20f26bff6c6b',
        build_change=source['build_change']);update_manifest(manifest)
    save(DEST/'snapshot-retry-authorization.json',{'max_additional_upload_attempts':1,
        'failed_deployment':'cfdc6059-afd8-4e5a-be18-20f26bff6c6b','reason':'same authorized payload; lossless transport reduced',
        'not_an_approval_review_rejection':True})
    print({'compact_bytes':archive.stat().st_size,'source_bundle_sha256':source['source_bundle_sha256'],
        'verified_runtime_files':len(runtime),'raw_observations_or_labels_changed':False})


if __name__=='__main__':main()
