"""Export a verified Git commit's build context, not the working tree."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
PREFIXES = ('api_gateway/', 'search_engine/', 'rec_models/', 'common/',
            'ct_pipeline/', 'simulator/', 'dashboard/', 'infra/railway/', 'frontend/src/')
EXACT = {'.dockerignore', 'persona/persona_registry.json',
         'frontend/package.json', 'frontend/package-lock.json', 'frontend/index.html',
         'tools/import_bundle.py', 'tools/bundle_common.py'}


def export():
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    remote = subprocess.check_output(['git', 'ls-remote', 'origin',
                                      'refs/heads/codex/v1-railway-20261123'], cwd=ROOT, text=True)
    if remote.split()[0] != sha:
        raise RuntimeError('deploy branch local/remote SHA mismatch')
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', sha],
                                    cwd=ROOT, text=True, encoding='utf-8').splitlines()
    selected = [path for path in paths if path in EXACT or path.startswith(PREFIXES)
                or path.startswith('requirements-') and path.endswith('.txt')
                or path.startswith('evaluation/') and '/' not in path[len('evaluation/'):]
                and path.endswith(('.py', '.jsonl'))
                or path.startswith(('frontend/tsconfig', 'frontend/vite.config'))]
    for path in selected:
        if '.env' in Path(path).parts or path.startswith(('data/', 'tmp/', 'output/')):
            raise ValueError('forbidden export path')
    destination = ROOT / 'tmp/railway-20261123' / ('source-' + sha)
    destination.mkdir(exist_ok=False)
    raw = subprocess.check_output(['git', 'archive', '--format=tar', sha, '--', *selected], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for member in archive.getmembers():
            if member.isdir():
                continue
            if not member.isfile() or member.name not in selected:
                raise ValueError('unexpected source member')
            target = destination / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    records = [{'path': name, 'sha256': hashlib.sha256((destination / name).read_bytes()).hexdigest()}
               for name in selected]
    proof = {'code_sha': sha, 'files': records,
             'scope': 'committed build files only; no data, secrets, raw, caches, user states'}
    (destination / 'railway-source.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
    (destination.parent / 'source-selection.json').write_text(
        json.dumps({**proof, 'directory': str(destination)}, indent=2), encoding='utf-8')
    print(json.dumps({'code_sha': sha, 'file_count': len(records), 'directory': str(destination)}, ensure_ascii=True))


if __name__ == '__main__':
    export()
