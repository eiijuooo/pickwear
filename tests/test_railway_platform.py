"""Offline deployment adapter checks, not backend acceptance re-evaluation."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_settings_project_only_allowlist_and_remove_secret_environment():
    runtime = load('railway_runtime', 'infra/railway/runtime.py')
    environment = {'ADMIN_TOKEN': 'test-only-token', 'APP_NAME': 'demo',
                   'UNRELATED_TOKEN': 'not-projected', 'AI_DISABLED': '1',
                   'AI_MEMBER_HOP_SECRET': 'isolated-test-private-hop',
                   'AI_PHOTO_MEMBER_DAILY_LIMIT': '1000', 'AI_PHOTO_SERVICE_DAILY_LIMIT': '5000',
                   'AI_PHOTO_DEMO_MEMBER_IDS': '', 'AI_PHOTO_DEMO_UNTIL': ''}
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / '.env'
        runtime.settings_file(environment, path)
        assert 'ADMIN_TOKEN="test-only-token"' in path.read_text()
        assert 'UNRELATED_TOKEN' not in path.read_text()
        assert 'ADMIN_TOKEN' not in environment
        assert environment['SETTINGS_FILE'] == str(path)
        assert 'AI_MEMBER_HOP_SECRET' not in environment
        assert 'AI_MEMBER_HOP_SECRET="isolated-test-private-hop"' in path.read_text()
        for key in ('AI_PHOTO_MEMBER_DAILY_LIMIT','AI_PHOTO_SERVICE_DAILY_LIMIT','AI_PHOTO_DEMO_MEMBER_IDS','AI_PHOTO_DEMO_UNTIL'):
            assert key+'=' in path.read_text()
        assert path.stat().st_mode & 0o777 == 0o600


def test_runtime_port_and_no_automatic_simulation():
    runtime = load('railway_runtime', 'infra/railway/runtime.py')
    assert runtime.command('search-engine', {'PORT': '8123'})[-4:] == ['--host', '0.0.0.0', '--port', '8123']
    assert runtime.command('simulator', {})[-1] == 'serve'


def test_selection_excludes_code_secret_raw_and_runtime():
    select = load('railway_data', 'tools/railway_prepare_data.py').selected_files
    paths = ['data/index/current', 'data/index/v/manifest.json', 'data/processed/items.parquet',
             'evaluation/reports/m6/metadata.json', 'data/raw/a.db', 'data/runtime/ledger.json',
             '.env', 'api_gateway/app.py']
    records = [{'path': path} for path in paths]
    assert [r['path'] for r in select({'files': records})] == paths[:4]


def test_proxy_contract_and_platform_resolver():
    config = (ROOT / 'infra/railway/frontend.conf.template').read_text()
    script = (ROOT / 'infra/railway/frontend-start.sh').read_text()
    assert 'location ^~ /api/admin/ { return 404; }' in config
    assert 'location = /api/admin { return 404; }' in config
    assert 'proxy_pass http://$gateway_address;' in config
    assert 'proxy_pass http://$gateway_address/' not in config
    assert 'proxy_set_header X-Admin-Token "";' in config
    assert 'client_max_body_size 8m' in config
    assert '/etc/resolv.conf' in script
    assert "envsubst '${GATEWAY_HOST} ${GATEWAY_PORT} ${PORT} ${RESOLVERS} ${ACCOUNT_PROXY_SECRET} ${SITE_AUTH_REALM}'" in script


def test_proxy_dns_matches_gateway_ipv4_listener():
    runtime = load('railway_runtime_proxy', 'infra/railway/runtime.py')
    command = runtime.command('api-gateway', {})
    config = (ROOT / 'infra/railway/frontend.conf.template').read_text()
    assert command[command.index('--host') + 1] == '0.0.0.0'
    assert 'resolver ${RESOLVERS} valid=5s ipv6=off;' in config
    # Preserve dynamic platform DNS, private-hop protection and URL routing.
    assert 'set $gateway_address ${GATEWAY_HOST}:${GATEWAY_PORT};' in config
    assert config.count('proxy_pass http://$gateway_address;') == 2
    assert 'proxy_set_header X-Account-Proxy-Key "${ACCOUNT_PROXY_SECRET}";' in config
    assert 'proxy_set_header X-Account-Client-IP $http_x_real_ip;' in config
    assert 'proxy_next_upstream' not in config


def test_provision_refuses_to_reset_existing_deployment():
    control = load('railway_control_test', 'tools/railway_control.py')
    with patch.object(control, 'check_capacity'), patch.object(control, 'cli', return_value='[{"deploymentId":"existing"}]'), patch.object(control, 'api') as mutate:
        with unittest.TestCase().assertRaisesRegex(RuntimeError, 'already exist'):
            control.provision()
        mutate.assert_not_called()


def test_dashboard_starts_only_with_a_private_login():
    dashboard = load('railway_dashboard_start', 'infra/railway/dashboard_start.py')
    for credentials in ({}, {'DASHBOARD_SITE_PASSWORD': 'unsafe\nmultiline-password-value'}):
        with patch.object(dashboard.subprocess, 'run') as command:
            with unittest.TestCase().assertRaisesRegex(ValueError, 'DASHBOARD_SITE_PASSWORD'):
                dashboard.password_hash(credentials)
            command.assert_not_called()


def test_dashboard_uses_a_separate_proxy_port():
    dashboard = load('railway_dashboard_start', 'infra/railway/dashboard_start.py')
    with unittest.TestCase().assertRaisesRegex(ValueError, 'proxy port'):
        dashboard.proxy_port({'PORT': str(dashboard.STREAMLIT_PORT)})
    assert dashboard.proxy_port({}) == 8501


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(value)
                              for name, value in globals().items()
                              if name.startswith('test_') and callable(value))
