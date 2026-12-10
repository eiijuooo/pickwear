"""Start/stop only the isolated Mac demo; run from the project root."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / 'tmp/mac-recovery-20261208'
PYTHON = RUNTIME / 'venv/bin/python'
NODE = Path('/Users/ga-eun/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')
PORTS = {'search': 8002, 'rec': 8003, 'gateway': 8000, 'frontend': 5173}
START_SECONDS = 45
POLL_SECONDS = 0.25
PID_FILE = RUNTIME / 'local-demo-process.json'
SCRIPT = str(Path(__file__).resolve())


def stop():
    if not PID_FILE.exists():
        print('Local demo is not running.')
        return
    state = json.loads(PID_FILE.read_text())
    pid = state['pid']
    command = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'command='],
                             capture_output=True, text=True).stdout
    if SCRIPT not in command:
        raise SystemExit('PID no longer identifies this local demo; no signal sent.')
    os.kill(pid, signal.SIGTERM)
    print('Stop requested for this local demo only.')


def wait_ready(process, url):
    start = time.monotonic()
    while time.monotonic() - start < START_SECONDS:
        if process.poll() is not None:
            raise RuntimeError('service_exited: see the role log')
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, ValueError):
            time.sleep(POLL_SECONDS)
    raise RuntimeError('service_readiness_timeout: ' + url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stop', action='store_true')
    args = parser.parse_args()
    if args.stop:
        return stop()
    os.umask(0o077)
    if not PYTHON.exists() or not NODE.exists():
        raise SystemExit('Run tools/mac_preview/setup.py first.')
    for port in PORTS.values():
        with socket.socket() as probe:
            try:
                probe.bind(('127.0.0.1', port))
            except OSError:
                raise SystemExit(f'Port {port} is occupied; stop its owner or this demo first.')
    logs = RUNTIME / 'local-logs'
    logs.mkdir(parents=True, exist_ok=True)
    processes, handles = [], []
    state = {'pid': os.getpid(), 'script': SCRIPT, 'ports': PORTS,
             'ai_disabled': True, 'redis': 'transient_memory',
             'images': 'local_snapshot_subset', 'member_auth': False}
    PID_FILE.write_text(json.dumps(state, indent=2) + '\n')
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        env = dict(os.environ, AI_DISABLED='1', PYTHONDONTWRITEBYTECODE='1')
        for role in ('search', 'rec', 'gateway'):
            handle = (logs / (role + '.log')).open('w')
            handles.append(handle)
            command = [str(PYTHON), '-m', 'uvicorn', 'tools.mac_preview.app:application',
                       '--factory', '--app-dir', str(ROOT), '--host', '127.0.0.1',
                       '--port', str(PORTS[role]), '--no-access-log']
            process = subprocess.Popen(command, cwd=ROOT,
                env=dict(env, PICKWEAR_LOCAL_ROLE=role), stdout=handle, stderr=subprocess.STDOUT)
            processes.append(process)
            wait_ready(process, f'http://127.0.0.1:{PORTS[role]}/health')
        handle = (logs / 'frontend.log').open('w')
        handles.append(handle)
        process = subprocess.Popen([str(NODE), str(ROOT / 'frontend/node_modules/vite/bin/vite.js'),
            '--host', '127.0.0.1', '--port', str(PORTS['frontend']), '--strictPort'],
            cwd=ROOT / 'frontend', env=dict(env, VITE_STYLE_V2='1', VITE_ACCOUNT_AUTH='0',
                VITE_API_BASE_URL=''), stdout=handle, stderr=subprocess.STDOUT)
        processes.append(process)
        wait_ready(process, f'http://127.0.0.1:{PORTS["frontend"]}')
        print('READY http://127.0.0.1:5173 | AI_DISABLED=1 | test memory + local images | no member persistence', flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(POLL_SECONDS)
        raise RuntimeError('A local service stopped; see local-logs.')
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for handle in handles:
            handle.close()
        PID_FILE.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
