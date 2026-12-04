"""Bind the reviewed source, actual role images, data and rollback references."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from common.style_artifact import digest
from common.style_policy import policy
from .paths import ROOT, read, save, sha
from .release_label import OUT
from .release_publish import immutable_data
from .stack import docker, NAME

ROLES = {'rec': 'rec-models', 'search': 'search-engine', 'gateway': 'api-gateway', 'frontend': 'frontend'}
ARCHIVE_PATHS = ['.dockerignore', 'common', 'api_gateway', 'search_engine', 'rec_models', 'persona',
    'ct_pipeline', 'simulator', 'evaluation', 'infra/railway', 'frontend/src', 'frontend/package.json',
    'frontend/package-lock.json', 'frontend/index.html', 'frontend/tsconfig.json', 'frontend/vite.config.ts',
    'tools/import_bundle.py', 'tools/bundle_common.py']


def main():
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    start, finish = [read(OUT/('runtime-'+x+'.json')) for x in ('start', 'finish')]
    historical = read(OUT/'preservation-start.json')
    prior_changed = [name for name, expected in historical['files'].items()
                     if not (ROOT/name).exists() or sha(ROOT/name) != expected]
    if prior_changed: raise ValueError('prior_evidence_changed:'+str(prior_changed))
    artifact = read(OUT/'real-label-candidate.json'); runtime = read(OUT/'artifact-runtime.json')
    source_files, mismatches = {}, []
    for role, data in runtime['roles'].items():
        for name, expected in data['source_files'].items():
            relative = name.removeprefix('/app/')
            if sha(ROOT/relative) != expected: mismatches.append(role+'/'+relative)
            committed = subprocess.check_output(['git', 'show', head+':'+relative], cwd=ROOT)
            if hashlib.sha256(committed).hexdigest() != expected: mismatches.append('git/'+relative)
            source_files[relative] = expected
    if mismatches: raise ValueError('image_source_mismatch:'+str(mismatches))
    packaged = json.loads(docker('exec', NAME+'-gateway', 'python', '-c',
        "import json,hashlib;from pathlib import Path;print(json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path('/app/persona/style_registry.json'),Path('/app/persona/policies/style-v2-20261130-candidate.json'),Path('/app/infra/railway/runtime.py')]}))"))
    for name, expected in packaged.items():
        if sha(ROOT/name.removeprefix('/app/')) != expected: raise ValueError('packaged_policy_mismatch')
    active = {r: docker('inspect', NAME+'-'+r, '--format', '{{.Image}}') for r in ROLES}
    images = read(OUT/'images.json')
    if any(active[r] != images['frontend' if r == 'frontend' else 'backend'] for r in active):
        raise ValueError('running_image_mismatch')
    preserved = {'old_evidence_files': len(historical['files']), 'old_evidence_changed': prior_changed,
        'local_images': start['local_images'] == finish['local_images'],
        'railway_services': start['railway_services'] == finish['railway_services'],
        'railway_volumes': start['railway_volumes'] == finish['railway_volumes'],
        'operating_ledgers': all(start[r]['used'] == finish[r]['used'] and start[r]['configuration'] == finish[r]['configuration']
                                 for r in ('api-gateway', 'search-engine')),
        'operating_assets': all(start['environments'][e] == finish['environments'][e] for e in ('local3000', 'railway'))}
    if not all(v for k, v in preserved.items() if isinstance(v, bool)): raise ValueError('operating_baseline_changed')
    archive = OUT/'deploy-source.tar'
    paths = ARCHIVE_PATHS+[p.name for p in ROOT.glob('requirements-*.txt')]
    subprocess.run(['git', 'archive', '--format=tar', '--output='+str(archive), head, '--', *paths], cwd=ROOT, check=True)
    evidence = {}
    for name in ('http-review', 'artifact-runtime', 'browser', 'legacy-browser', 'hub-check', 'final-smoke', 'final-smoke-first'):
        data = read(OUT/(name+'.json')); checks = data.get('checks', [])
        evidence[name] = {'path': str((OUT/(name+'.json')).relative_to(ROOT)), 'sha256': sha(OUT/(name+'.json')),
                          'passed': sum(c['passed'] for c in checks), 'total': len(checks)}
    old = read(ROOT/'output/style-integration-20261130/completion.json')
    metadata = ROOT/'tmp/v1-demo-candidate-20261126/state/index/v20261125-0215/manifest.json'
    manifest = {'manifest_version': 1, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'source_sha': head, 'branch': 'codex/v1-style-integration-20261130',
        'status': 'isolated_real_label_candidate_pending_representative_review_and_exact_release_approval',
        'operating_deployment_performed': False, 'published_label_count': 0,
        'candidate_urls': {'customer': 'http://127.0.0.1:19701/', 'review': 'http://127.0.0.1:19700/'},
        'roles': {long: {'candidate_image_digest': active[short],
                        'dockerfile': 'infra/railway/'+('frontend' if short == 'frontend' else 'backend')+'.Dockerfile',
                        'role': long, 'rollback': finish['railway_services'][long]} for short, long in ROLES.items()},
        'frontend': finish['environments']['candidate19701'], 'build_args': {'VITE_STYLE_V2': '1'},
        'catalog': {'version': artifact['catalog_version'], 'manifest_file_sha256': sha(metadata),
                    'manifest_content_sha256': digest(read(metadata)), 'service_items': 10246},
        'policy': {'version': policy()['version'], 'file_sha256': sha(ROOT/'persona/style_registry.json'),
                   'content_sha256': digest(policy()), 'ranking_bonus': .02},
        'labels': {'path': str((OUT/'real-label-candidate.json').relative_to(ROOT)),
                   'file_sha256': sha(OUT/'real-label-candidate.json'), 'version': artifact['label_version'],
                   'effective_version': artifact['label_version']+'@'+sha(OUT/'real-label-candidate.json')[:12],
                   'immutable_evidence_sha256': digest(immutable_data(artifact)), 'scope': artifact['scope'],
                   'candidate_count': len(artifact['items']), 'style_positive': 7, 'neutral': 2,
                   'held_item_ids': sorted(artifact['held']), 'coverage': read(OUT/'label-audit.json')['style_counts'],
                   'approved': False, 'human_reviewed': 0},
        'publication_plan': {'path': str((OUT/'publication-plan.json').relative_to(ROOT)),
                             'sha256': sha(OUT/'publication-plan.json'), 'approved': False},
        'production_settings_after_approval_only': {'STYLE_V2_ENABLED': '1', 'STYLE_RUNTIME': 'production',
            'STYLE_ALLOW_FIXTURE': '0', 'STYLE_ALLOW_REVIEW': '0', 'STYLE_RANK_BONUS': '.02',
            'STYLE_LABEL_PATH': '/state/styles/ai-v5-partial-20261130-release1.json',
            'STYLE_LABEL_VERSION': 'ai-v5-partial-20261130-release1',
            'STYLE_LABEL_SHA256': 'must be publication-receipt.json release_sha256; candidate hash is forbidden here'},
        'deployment_order': ['rec-models', 'search-engine', 'api-gateway', 'frontend'],
        'rollback_order': ['frontend', 'api-gateway', 'search-engine', 'rec-models'],
        'rollback_keeps': ['catalog current', 'volumes', 'style and legacy profiles', 'AI ledger and limits', 'authentication'],
        'candidate_previous': {'source_sha': old['code_sha'], 'images': old['images'],
                               'label_path': 'output/style-integration-20261130/fixture-labels.json',
                               'scope': 'historical isolated fixture only; never use for production'},
        'environment_gates': {'Railway': 'matching v20261125-0215; representative + exact release approval pending',
            'local3000': 'v20261119-2200 cannot load v20261125-0215 artifact; separate catalog consent or separately validated matching artifact required',
            'prior19695': 'ConnectError; not a live comparison baseline'},
        'ct': 'shared module packaging only; no evaluation/start/deployment; retain CT_RUN_EVAL=0',
        'source_archive': {'path': str(archive.relative_to(ROOT)), 'sha256': sha(archive),
                           'scope': 'tracked deployment sources only; no labels, images, .env, raw data or backups'},
        'image_source_files': source_files, 'packaged_policy_files': packaged,
        'evidence': evidence, 'preservation': preserved, 'usage': read(OUT/'usage.json'),
        'operating_baseline': {'observed_at_utc': finish['observed_at_utc'], 'local_images': finish['local_images'],
            'environments': finish['environments'], 'volumes': finish['railway_volumes'],
            'AI_used': {r: finish[r]['used'] for r in ('api-gateway', 'search-engine')}}}
    save(OUT/'deployment-manifest.json', manifest)
    print({'source_sha': head, 'artifact_items': len(artifact['items']), 'published': 0,
           'image_sources_match': len(source_files), 'preserved_files': preserved['old_evidence_files']})


if __name__ == '__main__': main()
