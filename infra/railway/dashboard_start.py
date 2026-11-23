"""Expose only the authenticated proxy; Streamlit listens on loopback."""
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
from threading import Event

from infra.railway.runtime import ROOT, settings_file

PROXY_PORT = 8501
STREAMLIT_PORT = 8502
SHUTDOWN_SECONDS = 6
TEMPLATE = Path(__file__).with_name('dashboard.conf.template')


def password_hash(environ):
    secret = environ.pop('DASHBOARD_SITE_PASSWORD', '')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{24,}', secret):
        raise ValueError('DASHBOARD_SITE_PASSWORD requires a random URL-safe secret')
    result = subprocess.run(['openssl', 'passwd', '-6', '-stdin'],
                            input=secret + '\n', capture_output=True, text=True, check=True)
    return result.stdout.strip()


def proxy_port(environ):
    port = int(environ.get('PORT', PROXY_PORT))
    if not 1 <= port <= 65535 or port == STREAMLIT_PORT:
        raise ValueError('invalid dashboard proxy port')
    return port


def proxy_config(directory, port, hashed_password):
    from grp import getgrnam

    group = getgrnam('www-data').gr_gid
    auth = directory / 'dashboard.htpasswd'
    auth.write_text('operator:' + hashed_password + '\n', encoding='ascii')
    os.chown(auth, -1, group)
    auth.chmod(0o640)
    os.chown(directory, -1, group)
    directory.chmod(0o750)
    config = directory / 'nginx.conf'
    config.write_text(TEMPLATE.read_text(encoding='utf-8')
                      .replace('__PORT__', str(port))
                      .replace('__STREAMLIT_PORT__', str(STREAMLIT_PORT))
                      .replace('__AUTH_FILE__', str(auth)), encoding='utf-8')
    return config


def serve(config):
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    commands = (
        [sys.executable, '-m', 'streamlit', 'run', 'dashboard/streamlit_app.py',
         '--server.address=127.0.0.1', f'--server.port={STREAMLIT_PORT}',
         '--browser.gatherUsageStats=false', '--server.enableStaticServing=true'],
        ['nginx', '-c', str(config), '-g', 'daemon off;'],
    )
    children = []
    try:
        for command in commands:
            children.append(subprocess.Popen(command))
        while not stop.wait(0.25):
            if any(child.poll() is not None for child in children):
                return 1
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=SHUTDOWN_SECONDS)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    port = proxy_port(os.environ)
    hashed = password_hash(os.environ)
    settings_file(os.environ, ROOT / '.env')
    with tempfile.TemporaryDirectory(prefix='railway-dashboard-') as directory:
        config = proxy_config(Path(directory), port, hashed)
        subprocess.run(['nginx', '-t', '-c', str(config)], check=True)
        return serve(config)


if __name__ == '__main__':
    raise SystemExit(main())
