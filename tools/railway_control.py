"""Explicit, isolated Railway deployment configuration; no delete/reset actions."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import re

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tmp/railway-cli/node_modules/@railway/cli/bin/railway.exe'
PROJECT = 'd8d49332-064e-44eb-b0e0-92b2710a192c'
ENVIRONMENT = 'cd8186ce-59e9-483b-a169-979c1b2a0072'
WORKSPACE = '33ff48e9-6cc4-44ca-ac70-d4059f86371e'
REGION = 'asia-southeast1-eqsg3a'
BRANCH = 'codex/v1-railway-20261123'
STATE = ROOT / 'data/runtime/railway-20261123'
EVIDENCE = ROOT / 'tmp/railway-20261123'
ROLES = ('redis', 'minio', 'search-engine', 'rec-models', 'api-gateway',
         'frontend', 'dashboard', 'ct-pipeline', 'simulator')
VOLUMES = {'redis': '/data', 'minio': '/data', 'search-engine': '/state',
           'rec-models': '/state', 'api-gateway': '/state', 'ct-pipeline': '/state',
           'simulator': '/state'}
PORTS = {'redis': '6379', 'minio': '9000', 'search-engine': '8002',
         'rec-models': '8003', 'api-gateway': '8000', 'frontend': '3000', 'dashboard': '8501'}
HEALTH = {'minio': '/minio/health/live', 'search-engine': '/health',
          'rec-models': '/health', 'api-gateway': '/health',
          'frontend': '/readyz', 'dashboard': '/_stcore/health'}


def cli(arguments, input_text=None):
    result = subprocess.run([str(CLI), *arguments], cwd=ROOT, input=input_text,
                            capture_output=True, text=True, encoding='utf-8')
    if result.returncode:
        # Never echo arguments/stdin; variables may contain deployment secrets.
        raise RuntimeError('Railway command failed: ' + result.stderr[:1500])
    return result.stdout


def api(query, variables=None):
    payload = json.dumps(variables or {})
    result = json.loads(cli(['api', query, '--variables', '@-', '--compact', '--allow-errors'], payload))
    if result.get('errors'):
        detail = json.dumps(result['errors'])
        protected = STATE / '.env'
        if protected.exists():
            for line in protected.read_text().splitlines():
                if '=' in line and len(line.split('=', 1)[1]) > 5:
                    detail = detail.replace(line.split('=', 1)[1], '[REDACTED]')
        raise RuntimeError('Railway API error: ' + detail)
    return result['data']


def inventory():
    result = json.loads(cli(['status', '--json']))
    if result['id'] != PROJECT:
        raise RuntimeError('CLI is linked to another project; refused')
    return result


def credentials():
    STATE.mkdir(parents=True, exist_ok=True)
    destination = STATE / '.env'
    if not destination.exists():
        values = {name: secrets.token_urlsafe(32) for name in
                  ('SITE_PASSWORD', 'DASHBOARD_SITE_PASSWORD', 'REDIS_PASSWORD', 'ADMIN_TOKEN',
                   'OBJECT_STORE_ACCESS_KEY', 'OBJECT_STORE_SECRET_KEY')}
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            output.write(''.join(f'{key}={value}\n' for key, value in values.items()))
    if os.name == 'nt':
        identity = subprocess.check_output(['whoami', '/user', '/fo', 'csv'])
        sid = re.search(rb'S-1-5-(?:\d+-)*\d+', identity)
        if not sid:
            raise RuntimeError('Windows owner SID unavailable')
        result = subprocess.run(['icacls', str(destination), '/inheritance:r',
                                 '/grant:r', '*' + sid.group().decode('ascii') + ':F',
                                 '*S-1-5-18:F'], capture_output=True)
        if result.returncode:
            raise RuntimeError('private credential file ACL failed')
    return dict(line.split('=', 1) for line in destination.read_text().splitlines() if '=' in line)


def variables(role, private):
    values = {'APP_NAME': 'Pickwear', 'APP_ROLE': role, 'AI_DISABLED': '1',
              'CT_RUN_EVAL': '0', 'GENERATION_MODEL': 'gemini-3.1-flash-lite',
              'GENERATION_THINKING_LEVEL': 'MINIMAL', 'LLM_PROVIDER': 'gemini',
              'QUERY_EMBEDDING_MODEL': 'gemini-embedding-2', 'EMBEDDING_DIM': '768',
              'AI_RUN_ID': 'railway-demo-20261123', 'AI_DAILY_LIMIT': '300',
              'AI_RUN_GENERATION_LIMIT': '0', 'AI_RUN_EMBEDDING_LIMIT': '0'}
    if role in PORTS:
        values['PORT'] = PORTS[role]
    if role == 'redis':
        return {'REDIS_PASSWORD': private['REDIS_PASSWORD'], 'PORT': PORTS[role]}
    if role == 'frontend':
        return {'PORT': PORTS[role], 'SITE_PASSWORD': private['SITE_PASSWORD'],
                'GATEWAY_HOST': 'api-gateway.railway.internal', 'GATEWAY_PORT': '8000'}
    if role in ('api-gateway', 'search-engine', 'rec-models', 'ct-pipeline'):
        values.update(DATA_DIR='/state/data',
                      REDIS_URL='redis://:' + private['REDIS_PASSWORD'] + '@redis.railway.internal:6379/0',
                      EVAL_REPORTS_DIR='/state/evaluation/reports')
    if role in ('api-gateway', 'minio'):
        values.update(OBJECT_STORE_ACCESS_KEY=private['OBJECT_STORE_ACCESS_KEY'],
                      OBJECT_STORE_SECRET_KEY=private['OBJECT_STORE_SECRET_KEY'],
                      OBJECT_STORE_BUCKET='pickwear-demo',
                      OBJECT_STORE_ENDPOINT='http://minio.railway.internal:9000')
    if role in ('api-gateway', 'dashboard', 'ct-pipeline'):
        values['ADMIN_TOKEN'] = private['ADMIN_TOKEN']
    if role == 'dashboard':
        values['DASHBOARD_SITE_PASSWORD'] = private['DASHBOARD_SITE_PASSWORD']
    if role == 'api-gateway':
        values.update(SEARCH_ENGINE_URL='http://search-engine.railway.internal:8002',
                      REC_MODELS_URL='http://rec-models.railway.internal:8003')
    if role in ('dashboard', 'ct-pipeline', 'simulator'):
        values['API_GATEWAY_URL'] = 'http://api-gateway.railway.internal:8000'
    if role == 'simulator':
        values['SIM_STATE_DIR'] = '/state/simulator'
    if role in ('api-gateway', 'search-engine', 'rec-models'):
        values.update(ATTR_MODE_CATEGORY='filter', ATTR_MODE_SUB_CATEGORY='filter',
                      ATTR_MODE_GENDER='filter', ATTR_MODE_COLOR_MAIN='soft',
                      ATTR_MODE_FIT='soft', ATTR_MODE_SEASON='soft')
    return values


def configured_services():
    return {edge['node']['name']: edge['node']['id']
            for edge in inventory()['services']['edges']}


def check_capacity():
    workspaces = api('query { me { workspaces { id customer { isTrialing isUsageSubscriber } subscriptionPlanLimit } } }')['me']['workspaces']
    workspace = next(w for w in workspaces if w['id'] == WORKSPACE)
    limits = workspace['subscriptionPlanLimit']
    if limits['project']['services'] < len(ROLES) or limits['volumes']['maxSizeMB'] < 5000:
        raise RuntimeError('account capacity insufficient; paid activation required, no bypass')
    return workspace


def provision():
    check_capacity()
    deployed = json.loads(cli(['service', 'list', '--json']))
    if any(row.get('deploymentId') for row in deployed):
        raise RuntimeError('initial provisioning refused: deployed services already exist; use targeted updates')
    known = configured_services()
    private = credentials()
    for role in ROLES:
        if role not in known:
            created = api('mutation($input:ServiceCreateInput!) { serviceCreate(input:$input) { id name } }',
                          {'input': {'projectId': PROJECT, 'environmentId': ENVIRONMENT, 'name': role}})
            known[role] = created['serviceCreate']['id']
        service = known[role]
        dockerfile = 'backend' if role not in ('redis', 'minio', 'frontend', 'dashboard') else role
        options = {'multiRegionConfig': {REGION: {'numReplicas': 1}},
                   'dockerfilePath': f'infra/railway/{dockerfile}.Dockerfile',
                   'rootDirectory': '/', 'restartPolicyType': 'ON_FAILURE',
                   'restartPolicyMaxRetries': 3, 'sleepApplication': False,
                   'healthcheckTimeout': 300}
        options['watchPatterns'] = (['/frontend/**', '/infra/railway/frontend*', '/.dockerignore']
                                   if role == 'frontend' else
                                   ['/common/**', '/api_gateway/**', '/search_engine/**',
                                    '/rec_models/**', '/dashboard/**', '/ct_pipeline/**',
                                    '/simulator/**', '/persona/**', '/requirements-*.txt',
                                    '/infra/railway/**', '/tools/import_bundle.py',
                                    '/tools/bundle_common.py', '/.dockerignore'])
        if role in HEALTH:
            options['healthcheckPath'] = HEALTH[role]
        # Three data readers start privately in a clearly identified staging mode.
        values = variables(role, private)
        if role in ('api-gateway', 'search-engine', 'rec-models'):
            values['BOOTSTRAP_ONLY'] = '1'
            options['healthcheckPath'] = '/readyz'
        api('mutation($serviceId:String!,$environmentId:String!,$input:ServiceInstanceUpdateInput!) { serviceInstanceUpdate(serviceId:$serviceId,environmentId:$environmentId,input:$input) }',
            {'serviceId': service, 'environmentId': ENVIRONMENT, 'input': options})
        api('mutation($input:VariableCollectionUpsertInput!) { variableCollectionUpsert(input:$input) }',
            {'input': {'projectId': PROJECT, 'environmentId': ENVIRONMENT, 'serviceId': service,
                       'variables': values, 'replace': False, 'skipDeploys': True}})
        print('configured', role, service, flush=True)
    current = inventory()
    env = next(e['node'] for e in current['environments']['edges'] if e['node']['id'] == ENVIRONMENT)
    attached = {edge['node'].get('serviceId') for edge in env['volumeInstances']['edges']}
    for role, mount in VOLUMES.items():
        if known[role] not in attached:
            result = api('mutation($input:VolumeCreateInput!) { volumeCreate(input:$input) { id } }',
                         {'input': {'projectId': PROJECT, 'environmentId': ENVIRONMENT,
                                    'serviceId': known[role], 'mountPath': mount, 'region': REGION}})
            print('new volume', role, result['volumeCreate']['id'], flush=True)
            # Explicit published API rate limit: one volume per 30 seconds.
            time.sleep(31)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / 'railway-services.json').write_text(json.dumps(inventory(), indent=2), encoding='utf-8')


def connect(role):
    if role not in ROLES:
        raise ValueError('unknown role')
    service = configured_services()[role]
    result = cli(['service', 'source', 'connect', '--service', service,
                  '--environment', ENVIRONMENT, '--project', PROJECT,
                  '--repo', 'eiijuooo/pickwear', '--branch', BRANCH, '--json'])
    print(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('capacity', 'provision', 'connect', 'inventory'))
    parser.add_argument('--role', choices=ROLES)
    args = parser.parse_args()
    if args.action == 'capacity':
        print(json.dumps(check_capacity()))
    elif args.action == 'provision':
        provision()
    elif args.action == 'connect':
        connect(args.role)
    else:
        print(json.dumps(inventory()))
