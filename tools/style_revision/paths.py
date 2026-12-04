from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/style-revision-20261130'
OLD = ROOT / 'output/style-label-20261130'
POLICY = ROOT / 'docs/proposals/style-revision-20261130.json'
CATALOG = ROOT / 'tmp/v1-price-stability-20261125/states/rec-models/index/v20261125-0215'


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str)+'\n', encoding='utf8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
