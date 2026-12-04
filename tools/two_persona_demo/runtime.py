"""Temporary loopback TLS edge + actual nginx template + 3 HTTP apps + SQLite.

No existing local services/configs are accessed. Test secrets stay under tmp.
The live Node transport validates the ephemeral CA and IP SAN; no system trust
store is changed. Native production-browser TLS is recorded separately.
"""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / '.venv/Scripts/python.exe'
NGINX = ROOT / 'tmp/member-mobile-runtime/nginx-1.28.3/nginx.exe'
WAIT_SECONDS = 80


def available():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def main():
    dist = Path(sys.argv[1]).resolve()
    assert ROOT / 'output' in dist.parents
    runtime_root = ROOT / 'tmp/member-mobile-runtime'
    work = Path(os.environ.get('MEMBER_RUNTIME_WORK', str(runtime_root / secrets.token_hex(5)))).resolve()
    assert runtime_root.resolve() in work.parents
    work.mkdir(parents=True, exist_ok=True)
    # ASCII relative paths avoid Windows nginx's Unicode command-line issue.
    def native_path(path):
        return os.path.relpath(path, work).replace('\\', '/')
    ports = {name: available() for name in ('gateway', 'search', 'rec', 'frontend', 'edge', 'old')}
    origin = 'https://127.0.0.1:' + str(ports['edge'])
    settings = work / '.env'
    values = dotenv_values(settings) if settings.exists() else {}
    secret = values.get('ACCOUNT_PROXY_SECRET') or secrets.token_hex(32)
    basic = values.get('TEST_VIEWER_PASSWORD') or secrets.token_urlsafe(20)
    if not settings.exists():
        settings.write_text(f'ACCOUNT_PROXY_SECRET={secret}\nTEST_VIEWER_PASSWORD={basic}\n', encoding='utf8')
    database = work / 'accounts.sqlite3'
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'isolated-member-test')])
    now = datetime.now(timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
        .sign(key, hashes.SHA256()))
    (work / 'test.key').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (work / 'test.crt').write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    spki = base64.b64encode(hashlib.sha256(key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest()).decode()
    (work / 'viewer.htpasswd').write_text('viewer:{SHA}'+base64.b64encode(hashlib.sha1(basic.encode()).digest()).decode()+'\n')
    template = (ROOT / 'infra/railway/frontend.conf.template').read_text(encoding='utf8')
    replacements = {'PORT': str(ports['frontend']), 'RESOLVERS': '127.0.0.1',
        'GATEWAY_HOST': '127.0.0.1', 'GATEWAY_PORT': str(ports['gateway']), 'ACCOUNT_PROXY_SECRET': secret}
    for k, v in replacements.items():
        template = template.replace('${'+k+'}', v)
    template = template.replace('listen '+str(ports['frontend']), 'listen 127.0.0.1:'+str(ports['frontend']))
    template = template.replace('/usr/share/nginx/html', '"'+native_path(dist)+'"').replace('/tmp/site.htpasswd', '"'+native_path(work/'viewer.htpasswd')+'"')
    # Old proxy without new attestations, for the gateway-first rollout boundary.
    old = template.replace(str(ports['frontend']), str(ports['old'])).replace(f'proxy_set_header X-Account-Proxy-Key "{secret}";', '').replace('proxy_set_header X-Account-Client-IP $http_x_real_ip;', '')
    edge = f'''server {{ listen 127.0.0.1:{ports['edge']} ssl;
      ssl_certificate "{native_path(work/'test.crt')}";
      ssl_certificate_key "{native_path(work/'test.key')}";
      location / {{ proxy_pass http://127.0.0.1:{ports['frontend']};
        proxy_set_header Host $host; proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr; }} }}'''
    mime = native_path(NGINX.parent/'conf/mime.types')
    conf = f'worker_processes 1; error_log logs/error.log; pid logs/nginx.pid; events {{ worker_connections 128; }} http {{ include "{mime}"; access_log off; {template} {old} {edge} }}'
    (work/'logs').mkdir(exist_ok=True)
    (work/'temp').mkdir(exist_ok=True)
    config = work/'nginx.conf'; config.write_text(conf, encoding='utf8')
    env = {**os.environ, 'AI_DISABLED': '1', 'ACCOUNT_AUTH_ENABLED': '1', 'ACCOUNT_DB_PATH': str(database),
        'ACCOUNT_ORIGIN': origin, 'SETTINGS_FILE': str(settings), 'PYTHONUTF8': '1',
        'SEARCH_ENGINE_URL': 'http://127.0.0.1:'+str(ports['search']), 'REC_MODELS_URL': 'http://127.0.0.1:'+str(ports['rec'])}
    procs = {}; logs = []; lock = None

    def stop(process):
        if process.poll() is None:
            # Windows venv launches a child interpreter; terminate that owned
            # tree as well, never all Python/nginx processes on the computer.
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
            process.wait(10)

    def start(role):
        module=os.environ.get('MEMBER_TEST_APP','tools.two_persona_demo.app')
        assert module in ('tools.two_persona_demo.app','tools.catalog_final.app')
        log = (work/(role+'.log')).open('ab'); logs.append(log)
        procs[role] = subprocess.Popen([str(PYTHON), '-m', 'uvicorn', module+':application',
            '--factory', '--host', '127.0.0.1', '--port', str(ports[role]), '--no-access-log'],
            env={**env, 'MEMBER_TEST_ROLE': role}, cwd=ROOT, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)

    def ready(role):
        until = time.monotonic()+WAIT_SECONDS
        with httpx.Client(trust_env=False) as c:
            while time.monotonic()<until:
                if procs[role].poll() is not None:
                    raise RuntimeError(role+'_process_exit; log under '+str(work))
                try:
                    if c.get('http://127.0.0.1:'+str(ports[role])+'/health').status_code == 200:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(.15)
        raise RuntimeError(role+'_not_ready')

    try:
        for role in ('rec','search','gateway'): start(role)
        for role in ('rec','search','gateway'): ready(role)
        args = [str(NGINX), '-p', './', '-c', 'nginx.conf']
        test = subprocess.run([*args, '-t'], cwd=work, capture_output=True, text=True, encoding='utf8', errors='replace')
        if test.returncode: raise RuntimeError('nginx configuration rejected: '+test.stderr)
        log = (work/'nginx.log').open('ab'); logs.append(log)
        procs['nginx'] = subprocess.Popen(args, cwd=work, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        result = {'ready': True, 'origin': origin, 'ports': ports, 'work': str(work), 'settings': str(settings),
            'database': str(database), 'spki': spki, 'nginx_test': test.stderr.strip(), 'pids': {k:p.pid for k,p in procs.items()}}
        print(json.dumps(result), flush=True)
        for line in sys.stdin:
            command = json.loads(line)['command']
            if command == 'stop': break
            if command == 'restart_gateway':
                stop(procs['gateway'])
                start('gateway'); ready('gateway')
            elif command == 'lock':
                lock = sqlite3.connect(database); lock.execute('BEGIN IMMEDIATE')
            elif command == 'unlock' and lock:
                lock.rollback(); lock.close(); lock = None
            elif command == 'backup':
                from tools.member_closet.storage import backup
                backup(database, work/'consistent-backup.sqlite3')
            print(json.dumps({'command': command, 'done': True}), flush=True)
    finally:
        if lock: lock.rollback(); lock.close()
        if 'nginx' in procs:
            subprocess.run([*args, '-s', 'quit'], cwd=work, capture_output=True)
        for p in reversed(list(procs.values())):
            stop(p)
        for log in logs: log.close()


if __name__ == '__main__': main()
