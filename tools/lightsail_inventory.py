"""Read-only pre-creation inventory; never guesses bundle or blueprint IDs."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

REGION = 'ap-northeast-2'
TIMEOUT_SECONDS = 45
APPROVED = {'ramSizeInGb': 8, 'cpuCount': 2, 'diskSizeInGb': 160, 'price': 44}


def read(cli, profile, *command):
    args = [cli, *command, '--region', REGION, '--no-cli-pager', '--output', 'json']
    if profile:
        args += ['--profile', profile]
    result = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                            env={**os.environ, 'AWS_MAX_ATTEMPTS': '1'})
    if result.returncode:
        # No debug/request headers or credential response is requested by this tool.
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def candidates(bundles):
    return [b for b in bundles if b.get('isActive') and
            all(b.get(k) == v for k, v in APPROVED.items()) and
            'LINUX_UNIX' in b.get('supportedPlatforms', [])]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--cli', default='aws')
    p.add_argument('--profile', default='')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise ValueError('preserve prior inventory; choose a new output')
    result = {'checked_at': datetime.now(timezone.utc).isoformat(), 'region': REGION,
              'approved': APPROVED, 'mutation_calls': 0}
    try:
        result['identity'] = read(a.cli, a.profile, 'sts', 'get-caller-identity')
        for name in ('instances', 'static-ips', 'bundles', 'blueprints', 'key-pairs'):
            result[name] = read(a.cli, a.profile, 'lightsail', 'get-' + name)
        result['matching_bundle_records'] = candidates(result['bundles']['bundles'])
        # Record exact returned blueprint fields for human confirmation of Ubuntu/architecture.
        result['ubuntu_blueprints'] = [b for b in result['blueprints']['blueprints']
                                       if 'ubuntu' in b.get('name', '').lower() and b.get('isActive')]
        result['status'] = 'read_only_inventory_complete; confirm architecture and IPv4 before creation'
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        result['status'] = 'blocked'
        result['error'] = str(error)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps({'status': result['status'], 'mutation_calls': 0}))
    if result['status'] == 'blocked':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
