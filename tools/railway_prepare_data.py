"""Select immutable release data for private Railway transfer; never touch source."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle_common import safe, validate_lifecycle, digest

ALLOWED_FILE_PREFIXES = ('data/index/', 'data/processed/', 'evaluation/reports/')
EXPECTED_SOURCE_SHA = 'aca16cc05701e3d35e04acab3b46043bcc7fe6f10e28e0c3fc9fc71a119dba18'


def selected_files(manifest):
    result = [record for record in manifest['files']
              if record['path'].startswith(ALLOWED_FILE_PREFIXES)]
    for record in result:
        safe(record['path'])
    current = [r for r in result if r['path'] == 'data/index/current']
    if len(current) != 1:
        raise ValueError('published current missing')
    return result


def prepare(source, destination, expected_sha=EXPECTED_SOURCE_SHA):
    if digest(source) != expected_sha:
        raise ValueError('source bundle SHA mismatch')
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(source, 'r') as original:
        manifest = json.load(original.extractfile('bundle-manifest.json'))
        validate_lifecycle(manifest['bucket']['lifecycle'])
        records = selected_files(manifest)
        outputs = []
        for name, objects in (('catalog-reports.tar', []),
                              ('catalog-assets.tar', manifest['objects'])):
            selected = {**manifest, 'files': records, 'objects': objects,
                        'railway_source_sha256': expected_sha}
            payload = json.dumps(selected, ensure_ascii=False, indent=2).encode('utf-8')
            target = destination / name
            with tarfile.open(target, 'x') as archive:
                header = tarfile.TarInfo('bundle-manifest.json')
                header.size = len(payload)
                archive.addfile(header, io.BytesIO(payload))
                for record in records + objects:
                    path = record['path']
                    safe(path)
                    if path.startswith('objects/') and (
                        path != 'objects/' + record['key'] or
                        not record['key'].startswith(('images/', 'runs/'))
                    ):
                        raise ValueError('unexpected object')
                    member = original.getmember(path)
                    if not member.isfile() or member.size != record['size']:
                        raise ValueError('invalid member')
                    # Existing importer performs per-file/object checks on arrival.
                    archive.addfile(member, original.extractfile(member))
            outputs.append({'path': str(target), 'size': target.stat().st_size,
                            'sha256': digest(target), 'files': len(records),
                            'objects': len(objects)})
        summary = {'source_sha256': expected_sha, 'catalog_version': manifest['catalog_version'],
                   'outputs': outputs, 'excluded': 'source, raw, secrets, user state, uploads'}
        (destination / 'transfer.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.destination), ensure_ascii=True))
