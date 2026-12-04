"""New deployment credentials only; no local .env or user-state restoration."""
import json
import os

KEYS = ('OBJECT_STORE_ACCESS_KEY', 'OBJECT_STORE_SECRET_KEY',
        'OBJECT_STORE_BUCKET', 'OBJECT_STORE_ENDPOINT')

fd = os.open('/app/.env', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.chmod('/app/.env', 0o600)
with os.fdopen(fd, 'w', encoding='utf-8') as output:
    for key in KEYS:
        output.write(key + '=' + json.dumps(os.environ[key]) + '\n')
os.environ['MINIO_ROOT_USER'] = os.environ.pop('OBJECT_STORE_ACCESS_KEY')
os.environ['MINIO_ROOT_PASSWORD'] = os.environ.pop('OBJECT_STORE_SECRET_KEY')
os.execvp('minio', ['minio', 'server', '/data', '--address',
                  ':' + os.environ.get('PORT', '9000'), '--console-address', ':9001', '--quiet'])
