"""Root .env -> Compose token -> role-only tmpfs .env, never logged."""
import os
import json
from pathlib import Path
import sys
import tempfile

ROLE_ENV = Path(tempfile.gettempdir()) / 'operator.env'


def prepare(environ, destination=ROLE_ENV):
    token = environ.pop('ADMIN_TOKEN', '')
    if not token.strip() or any(c in token for c in ('\r', '\n')):
        raise RuntimeError('valid ADMIN_TOKEN required in project .env')
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as output:
        output.write('ADMIN_TOKEN=' + json.dumps(token, ensure_ascii=False) + '\n')
    environ['SETTINGS_FILE'] = str(destination)


def main():
    prepare(os.environ)
    if len(sys.argv) < 2:
        raise RuntimeError('role command required')
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == '__main__':main()
