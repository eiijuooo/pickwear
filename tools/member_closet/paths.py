"""Separate follow-up outputs from immutable 12/01 candidate evidence."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'output/member-closet-20261201'
OUT = Path(os.environ.get('MEMBER_OUTPUT', str(ROOT / 'output/member-closet-20261202'))).resolve()
assert ROOT / 'output' in OUT.parents
OUT.mkdir(parents=True, exist_ok=True)
