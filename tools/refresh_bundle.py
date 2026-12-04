"""Refresh source payload while reusing already exported immutable object bytes."""
import argparse,io,json,tarfile
from pathlib import Path
from export_bundle import ROOT,sources
from bundle_common import digest,file_record,write_json
from dotenv import dotenv_values


def main():
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('target');a=p.parse_args()
    source=Path(a.source);target=Path(a.target)
    side=json.loads(source.with_suffix(source.suffix+'.json').read_text())
    if digest(source)!=side['sha256']:raise ValueError('source bundle mismatch')
    version,files=sources(ROOT)
    private=[v.encode() for k,v in dotenv_values(ROOT/'.env').items() if v and len(v)>8 and any(s in k for s in ('KEY','TOKEN','PASSWORD','SECRET'))]
    if any(any(value in f.read_bytes() for value in private) for f in files):raise ValueError('secret detected in source')
    with tarfile.open(source,'r') as old,tarfile.open(target,'x') as new:
        manifest=json.load(old.extractfile('bundle-manifest.json'))
        if version!=manifest['catalog_version']:raise ValueError('catalog changed')
        manifest['files']=[file_record(f,str(f.relative_to(ROOT)).replace('\\','/')) for f in files]
        manifest['refresh_from_sha256']=side['sha256']
        payload=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
        member=tarfile.TarInfo('bundle-manifest.json');member.size=len(payload);new.addfile(member,io.BytesIO(payload))
        for f in files:new.add(f,arcname=str(f.relative_to(ROOT)).replace('\\','/'),recursive=False)
        for member in old.getmembers():
            if member.name.startswith('objects/'):
                with old.extractfile(member) as data:new.addfile(member,data)
    write_json(target.with_suffix(target.suffix+'.json'),{'sha256':digest(target),'bytes':target.stat().st_size,
               'files':len(files),'objects':len(manifest['objects']),'catalog_version':version})
    target.with_suffix(target.suffix+'.sha256').write_text(digest(target)+'  '+target.name+'\n',encoding='ascii')
    print('refreshed code bundle; object bytes reused without network or preprocessing')


if __name__=='__main__':main()
