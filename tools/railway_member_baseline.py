"""Accept the approved member release only after its immutable external evidence."""
from copy import deepcopy
import hashlib
import json

REPORT='output/member-release-20261203/release-manifest.json'
REPORT_SHA256='0903b1daa931c6b9778d7f1370770112e1105bf6e1354dd8038c0532b2e10f58'
SOURCE='f545c7f7482579f99eacdf4e6afa2ee790aa6a43'
ROLES=('api-gateway','frontend')
POLICY='style-v2-20261130-r2'
CATALOG='v20261125-0215'
LABELS=24
BONUS=.02


def apply_verified_member(expected,receipt):
    assert receipt['schema']=='member-mentoring-operating-release-v1'
    assert all(receipt[k] for k in ('completed','uploaded','remote_built','activated','external_verified'))
    assert not receipt['local_services_changed']
    assert receipt['source_sha']==SOURCE
    assert receipt['policy']==POLICY and receipt['catalog']==CATALOG
    assert receipt['selection_policy']=='complete-first-v1'
    assert receipt['labels']==LABELS and receipt['bonus']==BONUS
    assert not any(receipt['AI']['own'].values())
    current=receipt['services'];rollback=receipt['rollback']['services']
    assert set(current)==set(expected['services']) and set(rollback)==set(ROLES)
    result=deepcopy(expected)
    for role,row in current.items():
        before=expected['services'][role]
        assert row['service']==before['service']
        if role not in ROLES:
            assert all(row[k]==before[k] for k in ('deployment','image'))
            continue
        assert all(rollback[role][k]==before[k] for k in ('service','deployment','image'))
        assert row['status']=='SUCCESS' and row['image']
        assert receipt['source_by_role'][role]==SOURCE
        result['services'][role].update(deployment=row['deployment'],image=row['image'])
    return result


def load_verified_member(root):
    path=root/REPORT
    assert hashlib.sha256(path.read_bytes()).hexdigest()==REPORT_SHA256
    receipt=json.loads(path.read_text(encoding='utf8'))
    for ref in receipt['verification'].values():
        p=(root/ref['path']).resolve();assert root.resolve() in p.parents
        assert hashlib.sha256(p.read_bytes()).hexdigest()==ref['sha256']
    return receipt
