import base64
import hashlib
import io
import json
import os
import shutil
from pathlib import Path
import subprocess
import tarfile
import urllib.request
import venv

WORK = Path(__file__).resolve().parents[2]
RUNTIME = WORK / 'tmp/mac-recovery-20261208'
NODE = shutil.which('node')
if not NODE:
    raise RuntimeError('Install Node.js and put node on PATH before setup.')
NPM_VERSION = '11.6.2'
os.umask(0o077)
MARKER = RUNTIME / '.pickwear-recovery-runtime'
if RUNTIME.exists() and not MARKER.exists() and any(RUNTIME.iterdir()):
    raise RuntimeError('Runtime path already exists without this recovery marker')
RUNTIME.mkdir(parents=True, mode=0o700, exist_ok=True)
MARKER.touch(mode=0o600, exist_ok=True)
ENV = RUNTIME / 'venv'
print('Creating fresh macOS Python environment', flush=True)
if not (ENV / 'bin/python').exists():
    venv.EnvBuilder(with_pip=True).create(ENV)
env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK='1', AI_DISABLED='1',
           AI_DAILY_LIMIT='0', AI_RUN_GENERATION_LIMIT='0', AI_RUN_EMBEDDING_LIMIT='0',
           PYTHONDONTWRITEBYTECODE='1', VITE_STYLE_V2='0', VITE_ACCOUNT_AUTH='0')
env['PATH'] = str(RUNTIME / 'bin') + ':' + env.get('PATH', '')
(RUNTIME / 'bin').mkdir(mode=0o700, exist_ok=True)
if (RUNTIME / 'bin/node').is_symlink() and os.readlink(RUNTIME / 'bin/node') != NODE:
    (RUNTIME / 'bin/node').unlink()
if not (RUNTIME / 'bin/node').exists():
    (RUNTIME / 'bin/node').symlink_to(NODE)
env['npm_config_cache'] = str(RUNTIME / 'npm-cache')
env['npm_config_audit'] = 'false'
env['npm_config_fund'] = 'false'


def run(name, command, cwd=WORK, overrides=None):
    print(name, flush=True)
    with (RUNTIME / (name + '.log')).open('w') as log:
        result = subprocess.run(command, cwd=cwd, env={**env, **(overrides or {})}, stdout=log, stderr=subprocess.STDOUT)
    print(json.dumps({'step': name, 'exit_code': result.returncode}), flush=True)
    return result.returncode


result = {}
result['python_dependencies'] = run('python-dependencies', [str(ENV / 'bin/python'), '-m', 'pip', 'install',
    '--no-cache-dir', '--index-url', 'https://pypi.org/simple', '-r', 'requirements-m4.txt', '-r', 'requirements-m1b.txt'])
if result['python_dependencies'] == 0:
    result['backend_tests'] = run('backend-tests', [str(ENV / 'bin/python'), '-m', 'unittest',
        'tests.test_search_core', 'tests.test_search_parser', 'tests.test_outfit', 'tests.test_request_boundary'])
print('Downloading verified npm package', flush=True)
metadata = json.load(urllib.request.urlopen(f'https://registry.npmjs.org/npm/{NPM_VERSION}', timeout=30))
distribution = metadata['dist']
blob = urllib.request.urlopen(distribution['tarball'], timeout=30).read()
algorithm, expected = distribution['integrity'].split('-', 1)
actual = base64.b64encode(hashlib.new(algorithm, blob).digest()).decode()
if actual != expected:
    raise RuntimeError('npm integrity check failed')
with tarfile.open(fileobj=io.BytesIO(blob), mode='r:gz') as archive:
    archive.extractall(RUNTIME / 'npm', filter='data')
npm = [NODE, str(RUNTIME / 'npm/package/bin/npm-cli.js')]
result['npm_version'] = NPM_VERSION
result['npm_ci'] = run('npm-ci', npm + ['ci', '--ignore-scripts', '--no-audit', '--no-fund'], WORK / 'frontend')
if result['npm_ci'] == 0:
    result['frontend_build'] = run('frontend-build', npm + ['run', 'build'], WORK / 'frontend', {'VITE_STYLE_V2':'1','VITE_ACCOUNT_AUTH':'1'})
    result['frontend_tests'] = run('frontend-tests', npm + ['test'], WORK / 'frontend')
(RUNTIME / 'setup-results.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result), flush=True)

exit_steps = ('python_dependencies', 'backend_tests', 'npm_ci', 'frontend_build', 'frontend_tests')
raise SystemExit(1 if any(result.get(step, 1) != 0 for step in exit_steps) else 0)
