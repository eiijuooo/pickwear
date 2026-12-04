"""Accept only a verified, published four-role style release receipt."""
from copy import deepcopy

ROLES=('rec-models','search-engine','api-gateway','frontend')


def apply_verified_style(expected, receipt):
    assert receipt['pass'] and set(receipt['roles'])==set(ROLES)
    assert receipt['source_sha']==receipt['approved_source_sha']
    assert receipt['publication_approved'] and receipt['published_count']==9
    assert receipt['release_artifact_sha256']!=receipt['candidate_artifact_sha256']
    assert receipt['external_browser_pass'] and receipt['local_browser_pass']
    assert receipt['other_services_unchanged'] and receipt['volumes_unchanged']
    assert not any(receipt['provider_delta'].values())
    assert all(receipt['checks'].values()) and all(receipt['other_variables_unchanged'].values())
    result=deepcopy(expected)
    for role in ROLES:
        value=receipt['roles'][role];before,after=value['before'],value['after']
        assert all(before[k]==expected['services'][role][k] for k in ('service','deployment','image'))
        assert after['service']==before['service'] and after['status']=='SUCCESS' and after['image']
        assert value['source_verified']
        result['services'][role].update(deployment=after['deployment'],image=after['image'])
    return result
