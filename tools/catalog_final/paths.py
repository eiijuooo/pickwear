from pathlib import Path
from tools.catalog_cleanup.audit import read,save,sha
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/catalog-final-20261203'
BASE=ROOT/'tmp/v1-demo-candidate-20261126/state/index/v20261125-0215'
LIVE=ROOT/'output/two-persona-release-20261203/release-data'
VERSION='v20261203-1935'
DATA=OUT/'isolated-data'
OUT.mkdir(parents=True,exist_ok=True)
