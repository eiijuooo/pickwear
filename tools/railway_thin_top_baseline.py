"""Pin the externally verified thin-top/V1 release, never accept live drift."""
from copy import deepcopy
import hashlib
import json

REPORT='output/thin-top-policy-20261201/release-manifest.json'
REPORT_SHA256='be04b7f12e29fbd147f3f6dfc6021d039a038621cb3feef1d55211f3ca5e263c'
SOURCE='1c80b30ece4fc338d9ffc2db0cadbb3ce65d1bca'
ROLES=('api-gateway','frontend')


def apply_verified_thin_top(expected,receipt):
    assert receipt['schema_version']=='thin-top-operating-release-v1'
    assert receipt['scope']=='top_requirement_only_keep_complete_first_v1'
    assert not receipt['local_runtime_changed'] and not any(receipt['additional_calls'].values())
    current=receipt['operating'];rollback=receipt['rollback']['services']
    assert current['checks_complete'] and current['outfit_policy']=='complete-first-v1'
    assert current['top_requirement_version']=='registered-thin-long-v1'
    assert current['style_policy']=='style-v2-20261130-r2' and current['style_bonus']==.02
    assert current['published_label_count']==24 and current['catalog_version']=='v20261125-0215'
    assert receipt['human']['in_scope_conditions']==2 and receipt['human']['in_scope_wear']==2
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


def load_verified_thin_top(root):
    path=root/REPORT;assert hashlib.sha256(path.read_bytes()).hexdigest()==REPORT_SHA256
    receipt=json.loads(path.read_text(encoding='utf8'))
    for ref in receipt['verification'].values():
        p=(root/ref['path']).resolve();assert root.resolve() in p.parents
        assert hashlib.sha256(p.read_bytes()).hexdigest()==ref['sha256']
    return receipt
