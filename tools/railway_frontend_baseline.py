"""Accept only a completed, externally verified frontend-only release receipt."""
from copy import deepcopy


def apply_verified_frontend(expected, receipt):
    before, after = receipt['before'], receipt['after']
    assert receipt['pass'] and receipt['changed_roles'] == ['frontend'], 'unverified scope'
    assert all(before[k] == expected['services']['frontend'][k]
               for k in ('service', 'deployment', 'image')), 'frontend baseline mismatch'
    assert after['service'] == before['service'] and after['status'] == 'SUCCESS' and after['image']
    assert len(receipt['source_sha']) == 40, 'missing source identity'
    assert receipt['catalog_version'] == 'v20261125-0215', 'unexpected catalog'
    assert all(receipt[k] for k in ('other_deployments_unchanged', 'volumes_unchanged',
                                   'variables_unchanged', 'external_browser_pass',
                                   'local_browser_pass')), 'preservation or verification failed'
    assert receipt['actual_assets'] and receipt['actual_assets'] == receipt['expected_assets'], 'bundle mismatch'
    assert receipt['provider_counter_delta'] and not any(receipt['provider_counter_delta'].values()), 'new AI calls'
    result = deepcopy(expected)
    result['services']['frontend'].update(deployment=after['deployment'], image=after['image'])
    return result
