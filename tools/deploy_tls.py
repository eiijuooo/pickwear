"""Deploy a validated production IP certificate; preserve files on nginx failure."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

COMPOSE = ['docker', 'compose', '-f', 'docker-compose.yml', '-f', 'docker-compose.prod.yml']
MIN_VALID_SECONDS = 3600


def run(args, *, cwd=None, data=None):
    return subprocess.run(args, cwd=cwd, input=data, capture_output=True, check=True).stdout


def validate(lineage, address):
    cert, key = lineage / 'fullchain.pem', lineage / 'privkey.pem'
    run(['openssl', 'x509', '-in', str(cert), '-noout', '-checkip', address])
    run(['openssl', 'x509', '-in', str(cert), '-noout', '-checkend', str(MIN_VALID_SECONDS)])
    public = run(['openssl', 'x509', '-in', str(cert), '-pubkey', '-noout'])
    private_public = run(['openssl', 'pkey', '-in', str(key), '-pubout'])
    if public != private_public:
        raise ValueError('certificate/key mismatch')
    # Verify publicly trusted chain. Staging must not become the live certificate.
    run(['openssl', 'verify', '-CApath', '/etc/ssl/certs', '-untrusted',
         str(lineage / 'chain.pem'), str(lineage / 'cert.pem')])
    return cert, key


def deploy(root, lineage, address, prepare=False):
    cert, key = validate(lineage, address)
    target = root / 'tls'
    target.mkdir(exist_ok=True, mode=0o700)
    names = ('fullchain.pem', 'privkey.pem')
    previous = {n: (target / n).read_bytes() if (target / n).exists() else None for n in names}
    with tempfile.TemporaryDirectory(dir=target) as temporary:
        for source, name in zip((cert, key), names):
            path = Path(temporary) / name
            shutil.copyfile(source, path)
            path.chmod(0o600)
        try:
            # Finish both copies before replacing either live file. In particular,
            # an ENOSPC/copy error must not leave a new cert with the old key.
            for name in names:
                os.replace(Path(temporary) / name, target / name)
            if not prepare:
                run(COMPOSE + ['exec', '-T', 'frontend', 'nginx', '-c',
                               '/etc/nginx/site/nginx.conf', '-t'], cwd=root)
                run(COMPOSE + ['exec', '-T', 'frontend', 'nginx', '-c',
                               '/etc/nginx/site/nginx.conf', '-s', 'reload'], cwd=root)
        except Exception:
            for name, data in previous.items():
                path = target / name
                if data is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(data)
                    path.chmod(0o600)
            raise
    print('validated certificate installed; ' + ('initial startup required' if prepare else 'nginx tested and reloaded'))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--lineage', type=Path, required=True)
    p.add_argument('--ip', required=True)
    p.add_argument('--prepare', action='store_true')
    a = p.parse_args()
    deploy(a.root.resolve(), a.lineage.resolve(), a.ip, a.prepare)


if __name__ == '__main__':
    main()
