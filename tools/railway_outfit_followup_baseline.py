"""Accept only the externally verified fixes-only release, never live drift."""
from copy import deepcopy
import hashlib
import json

REPORT='output/outfit-style-followup-20261201/release-manifest.json'
REPORT_SHA256='cdf52465b375c06520351ae126889d1d27bfc1cf68b74d5483aa932fe6ec05fa'
SOURCE='93925abbb9ddc3b057853311789279d5bd4e63b4'
ROLES=('api-gateway','frontend')


def apply_verified_followup(expected,receipt):
    assert receipt['schema_version']=='outfit-style-operating-release-v1'
    assert receipt['scope']=='fixes_only' and not receipt['local_runtime_changed']
    current=receipt['operating'];rollback=receipt['rollback']['services']
    assert current['checks_complete'] and current['outfit_policy']=='complete-first-v1'
    assert current['style_policy']=='style-v2-20261130-r2' and current['style_bonus']==.02
    assert current['published_label_count']==24 and current['catalog_version']=='v20261125-0215'
    assert not any(receipt['additional_calls'].values())
    assert set(rollback)==set(ROLES) and set(current['services'])==set(expected['services'])
    result=deepcopy(expected)
    for role,row in current['services'].items():
        before=expected['services'][role];assert row['service']==before['service']
        if role not in ROLES:
            assert all(row[k]==before[k] for k in ('deployment','image'))
            continue
        assert all(rollback[role][k]==before[k] for k in ('service','deployment','image'))
        assert row['status']=='SUCCESS' and row['image'] and current['source_by_role'][role]==SOURCE
        result['services'][role].update(deployment=row['deployment'],image=row['image'])
    return result


def load_verified_followup(root):
    path=root/REPORT;assert hashlib.sha256(path.read_bytes()).hexdigest()==REPORT_SHA256
    receipt=json.loads(path.read_text(encoding='utf8'))
    for reference in receipt['verification'].values():
        p=(root/reference['path']).resolve();assert root.resolve() in p.parents
        assert hashlib.sha256(p.read_bytes()).hexdigest()==reference['sha256']
    return receipt
