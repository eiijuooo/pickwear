"""Offline guards for accepting the intended demo release; never contacts Railway."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import railway_demo_readiness as readiness

ROLES = ('search-engine', 'api-gateway', 'frontend', 'redis', 'minio',
         'rec-models', 'dashboard', 'ct-pipeline', 'simulator')


def fixtures():
    old = {'services': {r: {'service': r, 'deployment': 'old-' + r,
        'image': 'image-old-' + r, 'status': 'SUCCESS'} for r in ROLES},
        'volumes': [{'id': 'volume-one', 'serviceId': 'redis', 'mountPath': '/data', 'state': 'CREATED'}]}
    release = {'release_audit': {'role_ids': {r: {'current': {
        'service': r, 'deployment': 'new-' + r, 'image': 'image-new-' + r,
        'status': 'SUCCESS'}} for r in readiness.UPDATED_ROLES}}}
    return old, release


def evidence(rows, volumes, expected):
    return {'services': rows, 'http': {'pass': True}, 'materials': {'pass': True},
            'provider_counter_delta': {'A3': 0, 'A4': 0, 'A5': 0},
            'shared_ai_state_matches': True, 'catalog_states_match': True,
            **readiness.compare_baseline(rows, volumes, expected)}


def test_only_approved_roles_advance_without_rewriting_historical_state():
    old, release = fixtures()
    preserved = deepcopy(old)
    expected = readiness.merge_baseline(old, release)
    assert old == preserved
    assert expected['volumes'] == old['volumes']
    for role in ROLES:
        assert expected['services'][role]['deployment'] == ('new-' if role in readiness.UPDATED_ROLES else 'old-') + role
    assert readiness.checks_pass(evidence(expected['services'], expected['volumes'], expected))


def test_healthy_old_frontend_is_not_accepted_as_latest_release():
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    observed = deepcopy(expected['services'])
    observed['frontend'] = old['services']['frontend']
    result = evidence(observed, expected['volumes'], expected)
    assert result['deployment_comparisons']['frontend']['match'] is False
    assert readiness.checks_pass(result) is False


def test_same_deployment_with_different_image_or_service_is_rejected():
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    for field in ('image', 'service'):
        observed = deepcopy(expected['services'])
        observed['search-engine'][field] = 'unexpected'
        assert readiness.checks_pass(evidence(observed, expected['volumes'], expected)) is False


def test_healthy_services_cannot_hide_a_changed_volume_mount():
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    volumes = deepcopy(expected['volumes'])
    volumes[0]['mountPath'] = '/wrong-path'
    assert readiness.checks_pass(evidence(expected['services'], volumes, expected)) is False


def test_missing_role_or_shared_ledger_disagreement_blocks_preflight():
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    observed = deepcopy(expected['services'])
    del observed['rec-models']
    assert readiness.checks_pass(evidence(observed, expected['volumes'], expected)) is False
    result = evidence(expected['services'], expected['volumes'], expected)
    result['shared_ai_state_matches'] = False
    assert readiness.checks_pass(result) is False
    result['shared_ai_state_matches'] = True
    result['provider_counter_delta']['A3'] = 1
    assert readiness.checks_pass(result) is False


def test_release_cannot_replace_another_service_or_expand_the_role_set():
    old, release = fixtures()
    release['release_audit']['role_ids']['frontend']['current']['service'] = 'foreign-service'
    with unittest.TestCase().assertRaisesRegex(AssertionError, 'another service'):
        readiness.merge_baseline(old, release)
    old, release = fixtures()
    release['release_audit']['role_ids']['redis'] = {}
    with unittest.TestCase().assertRaisesRegex(AssertionError, 'role set'):
        readiness.merge_baseline(old, release)


def test_price_pointer_alone_cannot_hide_stale_loaded_catalog_or_manifest():
    states = {r: {'status': 200, 'loaded': 'new', 'pointer': 'new',
        'manifest_sha256': 'published-hash'} for r in readiness.CATALOG_PORTS}
    assert readiness.compare_catalogs(states, 'new', 'published-hash')
    for field, value in [('loaded', 'old'), ('pointer', 'old'),
                         ('manifest_sha256', 'unpublished-hash'), ('status', 503)]:
        changed = deepcopy(states)
        changed['search-engine'][field] = value
        assert not readiness.compare_catalogs(changed, 'new', 'published-hash')
    assert not readiness.compare_catalogs({}, 'new', 'published-hash')
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    result = evidence(expected['services'], expected['volumes'], expected)
    result['catalog_states_match'] = False
    assert not readiness.checks_pass(result)


def auth_fixture():
    old, release = fixtures()
    expected = readiness.merge_baseline(old, release)
    receipt = {'before_deployment': deepcopy(expected['services']['frontend']),
        'after_deployment': {'service': 'frontend', 'deployment': 'auth-frontend',
                             'image': 'auth-image', 'status': 'SUCCESS'},
        'pass': True, 'changed_variable_names': ['SITE_PASSWORD'],
        'before_assets': {'html': 'same'}, 'after_assets': {'html': 'same'},
        'checks': {'new_viewer': {'status': 200, 'expected': 200}},
        **{k: True for k in ('other_deployments_unchanged', 'volumes_unchanged',
                            'admin_private_file_unchanged', 'private_acl_unchanged')}}
    return expected, receipt


def test_verified_auth_advances_only_frontend_without_rewriting_release():
    expected, receipt = auth_fixture()
    original = deepcopy(expected)
    result = readiness.apply_verified_auth(expected, receipt)
    assert expected == original
    assert result['services'].pop('frontend')['deployment'] == 'auth-frontend'
    original['services'].pop('frontend')
    assert result == original


def test_auth_redeploy_cannot_hide_code_changes_or_unverified_login():
    for field, value in [('pass', False), ('changed_variable_names', ['SITE_PASSWORD', 'OTHER']),
                         ('after_assets', {'html': 'changed'}), ('volumes_unchanged', False)]:
        expected, receipt = auth_fixture()
        receipt[field] = value
        with unittest.TestCase().assertRaises(AssertionError):
            readiness.apply_verified_auth(expected, receipt)
    expected, receipt = auth_fixture()
    receipt['before_deployment']['deployment'] = 'unreviewed'
    with unittest.TestCase().assertRaisesRegex(AssertionError, 'baseline'):
        readiness.apply_verified_auth(expected, receipt)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(value)
        for name, value in globals().items() if name.startswith('test_') and callable(value))
