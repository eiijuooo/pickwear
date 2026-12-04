"""Paths and versions for the explicitly authorized, separate labeling experiment."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'output/style-label-20261130'
CATALOG = ROOT/'tmp/v1-price-stability-20261125/states/rec-models/index/v20261125-0215'
CRITERIA = ROOT/'docs/proposals/style-criteria-20261130.json'
OUT.mkdir(exist_ok=True)


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str)+'\n', encoding='utf8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
