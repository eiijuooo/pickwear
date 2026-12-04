import hashlib
import json
import sys
from pathlib import Path
from datetime import datetime, timezone
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/railway-quality-20261201'
CUSTOMER = 'https://frontend-production-4a46f225.up.railway.app'
CATALOG = 'v20261125-0215'
PUBLISHED = ROOT / 'output/style-final-20261130/ai-v5-partial-20261130-release1.json'
LEDGER = ROOT / 'output/style-release-20261130/experiment-ledger.sqlite'
SNAPSHOT = ROOT / 'tmp/v1-demo-candidate-20261126/state'
PHOTO = ROOT / 'output/railway-demo-20261204/테스트 바지.png'
sys.path.insert(0, str(ROOT / 'tools'))
from railway_control import cli, inventory, PROJECT, ENVIRONMENT
from railway_demo_prepare import service_rows, remote, STATS


def read(path): return json.loads(path.read_text(encoding='utf8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()


def save(path, value, exclusive=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded=json.dumps(value, ensure_ascii=False, indent=2, default=lambda v:v.isoformat())+'\n'
    with path.open('x' if exclusive else 'w', encoding='utf8') as handle:
        handle.write(encoded)


def client():
    cfg = dotenv_values(ROOT / 'data/runtime/railway-20261123/demo-access.env', interpolate=False)
    return httpx.Client(base_url=CUSTOMER, auth=('viewer', cfg['DEMO_PASSWORD']),
                        trust_env=False, timeout=30)


def guard(style):
    return {k: style[k] for k in ('preference_mode', 'policy_version', 'label_version', 'target_audience')} | {
        'expected_feature_version': style['feature_version'], 'expected_catalog_version': style['catalog_version']}
