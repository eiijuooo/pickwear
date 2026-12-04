"""Explicit TEST-only proxy attestation; never used by a deployment process."""
ORIGIN = 'https://member.test'
SECRET = 'a1' * 32


def account_settings(folder):
    from infra.railway.runtime import settings_file
    path = folder/'.env'
    values = {'ACCOUNT_PROXY_SECRET': SECRET}
    settings_file(values, path)
    assert 'ACCOUNT_PROXY_SECRET' not in values
    return {'SETTINGS_FILE': str(path)}


def proxy_headers(ip='192.0.2.10'):
    return {'Origin': ORIGIN, 'X-Account-Proxy-Key': SECRET, 'X-Account-Client-IP': ip}
