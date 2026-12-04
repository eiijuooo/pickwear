"""Only accept the verified +100 embedding configuration redeploy receipt."""
from copy import deepcopy

ROLES = ('search-engine', 'api-gateway')
AUTHORIZED_EMBEDDING_INCREMENT = 100


def apply_verified_capacity(expected, receipt):
    assert receipt['pass'] and set(receipt['roles']) == set(ROLES), 'unverified capacity release'
    assert receipt['changed_variable_names'] == ['AI_RUN_EMBEDDING_LIMIT'], 'unexpected scope'
    assert receipt['new_limit'] == receipt['baseline_used'] + AUTHORIZED_EMBEDDING_INCREMENT, 'unapproved limit'
    assert all(receipt[k] for k in ('other_services_unchanged', 'volumes_unchanged', 'customer_assets_unchanged'))
    result = deepcopy(expected)
    for role in ROLES:
        row = receipt['roles'][role];before, after = row['before'], row['after']
        assert all(before[k] == expected['services'][role][k] for k in ('service','deployment','image')), 'baseline mismatch'
        assert after['service'] == before['service'] and after['status'] == 'SUCCESS' and after['image']
        assert row['same_source'] and row['other_variables_unchanged'], 'source or other configuration changed'
        configuration = deepcopy(row['before_configuration'])
        configuration['usage_policy']['embedding_limit'] = str(receipt['new_limit'])
        assert configuration == row['after_configuration'], 'runtime limit mismatch'
        result['services'][role].update(deployment=after['deployment'], image=after['image'])
    return result
