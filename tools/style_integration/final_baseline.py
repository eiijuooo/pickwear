"""Rehash preserved candidate material before edits; no operating mutations."""
import hashlib
import json
import subprocess
from pathlib import Path
from common.style_artifact import digest
from common.style_policy import policy
from .paths import ROOT, read, save, sha
from .stack import NAME, STATE, docker

OUT = ROOT/'output/style-final-20261130'
PREVIOUS = ROOT/'output/style-release-20261130'


def main():
    OUT.mkdir(exist_ok=True)
    target = OUT/'baseline.json'
    if target.exists():
        raise ValueError('baseline already recorded; do not overwrite')
    manifest = read(PREVIOUS/'deployment-manifest.json')
    checks = []

    def check(name, actual, expected):
        checks.append({'name': name, 'actual': actual, 'expected': expected, 'passed': actual == expected})

    for value in [manifest['source_archive'], manifest['publication_plan'], *manifest['evidence'].values()]:
        check(value['path'], sha(ROOT/value['path']), value['sha256'])
    for path, expected in manifest['image_source_files'].items():
        check('source/'+path, sha(ROOT/path), expected)
    for role, long in [('rec','rec-models'),('search','search-engine'),('gateway','api-gateway'),('frontend','frontend')]:
        check('running-image/'+role, docker('inspect',NAME+'-'+role,'--format','{{.Image}}'),
              manifest['roles'][long]['candidate_image_digest'])
        if role != 'frontend':
            expected = {**{'/app/'+k:v for k,v in manifest['image_source_files'].items()}, **manifest['packaged_policy_files']}
            code = "import json,sys,hashlib;from pathlib import Path;v=json.load(sys.stdin);print(json.dumps({p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in v}))"
            actual = json.loads(docker('exec','-i',NAME+'-'+role,'python','-c',code,data=json.dumps(expected)))
            for p, h in expected.items(): check('image/'+role+p,actual[p],h)
    check('policy-file',sha(ROOT/'persona/style_registry.json'),manifest['policy']['file_sha256'])
    check('policy-content',digest(policy()),manifest['policy']['content_sha256'])
    check('catalog-manifest',sha(STATE/'index/v20261125-0215/manifest.json'),manifest['catalog']['manifest_file_sha256'])
    artifact = read(ROOT/manifest['labels']['path'])
    check('label-file',sha(ROOT/manifest['labels']['path']),manifest['labels']['file_sha256'])
    for h, raw in artifact['source_records'].items(): check('raw-response/'+h,hashlib.sha256(raw.encode()).hexdigest(),h)
    # Independently hash actual image files, including original and target crops.
    images = {}
    for base in [PREVIOUS,ROOT/'output/style-integration-20261130',ROOT/'output/style-revision-20261130']:
        for p in base.rglob('*'):
            if p.is_file() and p.suffix.lower() in ('.png','.jpg','.jpeg','.webp'):
                images.setdefault(sha(p),[]).append(str(p.relative_to(ROOT)))
    for key, item in artifact['items'].items():
        b = item['binding']
        for field in ('image_sha256','original_image_sha256'):
            expected = b.get(field) or (b['image_sha256'] if field=='original_image_sha256' and not b.get('input_crop') else '')
            check('image-material/'+key+'/'+field,bool(images.get(expected)),True)
    old = read(PREVIOUS/'preservation-start.json')
    for p,h in old['files'].items(): check('historical/'+p,sha(ROOT/p),h)
    files = {str(p.relative_to(ROOT)):sha(p) for p in PREVIOUS.rglob('*') if p.is_file()}
    result = {'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'previous_manifest_sha256':sha(PREVIOUS/'deployment-manifest.json'),'checks':checks,
        'preserved_files':files,'verified_image_material':images,
        'git_status':subprocess.check_output(['git','status','--short'],cwd=ROOT,text=True)}
    save(target,result)
    print(json.dumps({'checks':len(checks),'failed':[c for c in checks if not c['passed']], 'preserved_files':len(files)}))


if __name__=='__main__': main()
