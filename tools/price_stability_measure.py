"""Reuse the existing 5-warmup/100-HTTP benchmark against the published prices."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import v1_candidate_measure as existing
from evaluation.collector import Collector

VERSION = 'v20261125-0215'
PREFIX = 'stability:'


def collector(folder, _unused_namespace):
    return Collector(folder, VERSION, 'http://api-gateway:8000',
                     'http://search-engine:8002', 'http://rec-models:8003',
                     'redis://redis:6379/0', PREFIX)


if __name__ == '__main__':
    assert sys.platform != 'win32', 'Run in isolated Linux evaluator on the test network'
    existing.OUT = Path('/evidence')
    existing.VERSION = VERSION
    existing.collector = collector
    original_seed = existing.seed_user
    existing.seed_user = lambda client, prefix, user, persona='value': original_seed(client, PREFIX, user, persona)
    existing.perf(VERSION)
