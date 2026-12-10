"""Railway-only process adapter; existing application contracts stay unchanged."""
import json
import os
from pathlib import Path
import sys

ROOT = Path('/app')
DEFAULT_PORTS = {'api-gateway': 8000, 'search-engine': 8002,
                 'rec-models': 8003, 'dashboard': 8501}
SETTINGS_KEYS = (
    'APP_NAME', 'AI_DISABLED', 'LLM_PROVIDER', 'LLM_API_KEY',
    'GENERATION_MODEL', 'GENERATION_THINKING_LEVEL', 'QUERY_EMBEDDING_MODEL',
    'EMBEDDING_DIM', 'AI_DAILY_LIMIT', 'AI_RUN_ID', 'AI_RUN_GENERATION_LIMIT',
    'AI_PHOTO_MEMBER_DAILY_LIMIT', 'AI_PHOTO_SERVICE_DAILY_LIMIT',
    'AI_PHOTO_DEMO_MEMBER_IDS', 'AI_PHOTO_DEMO_UNTIL', 'AI_MEMBER_HOP_SECRET',
    'AI_RUN_EMBEDDING_LIMIT', 'ADMIN_TOKEN', 'OBJECT_STORE_ENDPOINT',
    'OBJECT_STORE_BUCKET', 'OBJECT_STORE_ACCESS_KEY', 'OBJECT_STORE_SECRET_KEY', 'ACCOUNT_PROXY_SECRET',
)
SECRET_KEYS = {'LLM_API_KEY', 'ADMIN_TOKEN', 'OBJECT_STORE_ACCESS_KEY',
               'OBJECT_STORE_SECRET_KEY', 'ACCOUNT_PROXY_SECRET', 'AI_MEMBER_HOP_SECRET'}


def settings_file(environ, destination):
    """Project server variables to the existing root .env reader, never stdout."""
    values = {key: environ[key] for key in SETTINGS_KEYS if key in environ}
    if any('\n' in value or '\r' in value for value in values.values()):
        raise ValueError('multiline platform setting refused')
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.chmod(destination, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as output:
        for key, value in values.items():
            output.write(f'{key}={json.dumps(value, ensure_ascii=False)}\n')
    # Operator clients can use the same private file without a token in argv.
    environ['SETTINGS_FILE'] = str(destination)
    for key in SECRET_KEYS:
        environ.pop(key, None)


def command(role, environ):
    if role in ('api-gateway', 'search-engine', 'rec-models'):
        module = role.replace('-', '_')
        return [sys.executable, '-m', 'uvicorn', f'{module}.app:app',
                '--host', '0.0.0.0', '--port', environ.get('PORT', str(DEFAULT_PORTS[role]))]
    if role == 'dashboard':
        return ['streamlit', 'run', 'dashboard/streamlit_app.py',
                '--server.address=0.0.0.0',
                '--server.port=' + environ.get('PORT', '8501'),
                '--browser.gatherUsageStats=false', '--server.enableStaticServing=true']
    if role == 'ct-pipeline':
        return [sys.executable, '-m', 'ct_pipeline.monitor']
    if role == 'simulator':
        return [sys.executable, '-m', 'simulator.main', 'serve']
    raise ValueError('unknown deployment role')


def bootstrap(port):
    """Private, temporary upload target. It does not pretend to be the app."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == '/readyz' else 503)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"status":"data_staging_only","application_ready":false}')
        def log_message(self, *_):
            pass
    HTTPServer(('0.0.0.0', port), Handler).serve_forever()


def main():
    role = os.environ['APP_ROLE']
    settings_file(os.environ, ROOT / '.env')
    if os.environ.get('BOOTSTRAP_ONLY') == '1':
        bootstrap(int(os.environ.get('PORT', '8000')))
        return
    args = command(role, os.environ)
    os.execvp(args[0], args)


if __name__ == '__main__':
    main()
