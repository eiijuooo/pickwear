"""Narrow, image-bound garment observations; not a style or human-wear label."""
import json
from functools import lru_cache
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'persona/policies/outfit_roles_20261201_v2.json'
VERSION='outfit-observations-20261201-v2'


@lru_cache(maxsize=1)
def records():
    data=json.loads(PATH.read_text(encoding='utf8'))
    if data.get('version')!=VERSION:raise ValueError('outfit_observation_version_mismatch')
    return {r['item_id']:r for r in data['records']}


def observation(item):
    record=records().get(item.get('item_id'))
    if not record or any(item.get(k)!=v for k,v in record['binding'].items()):return None
    return record
