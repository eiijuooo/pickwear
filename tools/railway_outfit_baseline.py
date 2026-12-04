"""Pinned, externally verified release only; ignore inherited candidate fields."""
from copy import deepcopy
import hashlib
import json

REPORT='output/outfit-completeness-20261201/release-manifest.json'
REPORT_SHA256='af13948aa5834000ccbd349b812f8c833475a86b5840273dd816b049c53a79fd'
ROLES=('rec-models','search-engine','api-gateway','frontend')


def apply_verified_outfit(expected,receipt):
    assert receipt['schema_version']=='outfit-operating-release-v1'
    current=receipt['operating']
    assert current['checks_complete'] and current['published_label_count']==24
    assert current['style_policy']=='style-v2-20261130-r2' and current['style_bonus']==.02
    assert current['catalog_version']=='v20261125-0215'
    assert not any(receipt['additional_calls'].values())
    assert set(current['services'])==set(expected['services'])
    result=deepcopy(expected)
    for role,row in current['services'].items():
        before=expected['services'][role];assert row['service']==before['service']
        if role not in ROLES:assert all(row[k]==before[k] for k in ('deployment','image'))
        else:
            assert row['status']=='SUCCESS' and row['image']
            result['services'][role].update(deployment=row['deployment'],image=row['image'])
    return result


def load_verified_outfit(root):
    path=root/REPORT;assert hashlib.sha256(path.read_bytes()).hexdigest()==REPORT_SHA256
    receipt=json.loads(path.read_text(encoding='utf8'))
    for reference in receipt['verification'].values():
        p=(root/reference['path']).resolve();assert root.resolve() in p.parents
        assert hashlib.sha256(p.read_bytes()).hexdigest()==reference['sha256']
    return receipt
