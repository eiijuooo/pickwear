"""Accept a verified three-role A4 receipt, never adopt unreviewed live drift."""
from copy import deepcopy

ROLES = ('search-engine', 'api-gateway', 'frontend')
GENERATION_LIMIT = 34


def apply_verified_a4(expected, receipt):
    assert receipt['pass'] and set(receipt['roles']) == set(ROLES)
    assert receipt['new_generation_limit'] == GENERATION_LIMIT
    assert receipt['changed_variable_names'] == ['AI_RUN_GENERATION_LIMIT']
    assert receipt['external_browser_pass'] and receipt['supplier_success_cases'] >= 1
    assert all(receipt[k] for k in ('other_services_unchanged', 'volumes_unchanged', 'catalog_unchanged', 'authentication_unchanged'))
    result = deepcopy(expected)
    for role in ROLES:
        row = receipt['roles'][role]; before, after = row['before'], row['after']
        assert all(before[k] == expected['services'][role][k] for k in ('service', 'deployment', 'image'))
        assert after['service'] == before['service'] and after['status'] == 'SUCCESS' and after['image']
        assert row['source_verified'] and row['other_variables_unchanged']
        result['services'][role].update(deployment=after['deployment'], image=after['image'])
    return result
