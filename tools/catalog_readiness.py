"""Read-only catalog readiness: pointer != loaded snapshot, HTTP 200 != ready."""
import json

ROLES = ('rec-models', 'search-engine', 'api-gateway')
PORTS = {'rec-models': 8003, 'search-engine': 8002, 'api-gateway': 8000}
HTTP_TIMEOUT_SECONDS = 3


def probe_code(port):
    # Catch application readiness errors inside the remote process. SSH failure
    # remains an observation error; no credentials or raw transport text escape.
    return f'''import json,os,hashlib,urllib.request,urllib.error
from pathlib import Path
from datetime import datetime,timezone
r={{'observed_at':datetime.now(timezone.utc).isoformat()}}
try:
 d=Path(os.environ['DATA_DIR']);v=(d/'index/current').read_text().strip();p=d/'index'/v
 m=(p/'manifest.json').read_bytes();manifest=json.loads(m)
 r.update(pointer=v,manifest_sha256=hashlib.sha256(m).hexdigest(),
          manifest_version=manifest.get('catalog_version'),published=manifest.get('published'))
except Exception as e:r['storage_error']=type(e).__name__
try:
 with urllib.request.urlopen('http://127.0.0.1:{port}/health',timeout={HTTP_TIMEOUT_SECONDS}) as response:
  r.update(health_status=response.status,health=json.load(response))
except urllib.error.HTTPError as e:
 r['health_status']=e.code
 try:r['health']=json.load(e)
 except Exception:r['health_error']='InvalidJSON'
except Exception as e:r['health_error']=type(e).__name__
print(json.dumps(r))'''


def assess(rows, expected_version, external, expected_manifest=None):
    reasons = []
    hashes = set()
    for role in ROLES:
        row = rows.get(role, {})
        body = row.get('health', {})
        if row.get('observation_error'):
            reasons.append(role + ':observation_failed')
        if row.get('pointer') != expected_version:
            reasons.append(role + ':pointer_mismatch')
        if row.get('manifest_version') != expected_version or row.get('published') is not True:
            reasons.append(role + ':manifest_not_published_expected_version')
        digest = row.get('manifest_sha256')
        if digest: hashes.add(digest)
        if not digest or expected_manifest and digest != expected_manifest:
            reasons.append(role + ':manifest_hash_mismatch')
        if row.get('health_status') != 200 or body.get('catalog_version') != expected_version:
            reasons.append(role + ':not_loaded')
        if body.get('status') != 'ok' or body.get('degraded'):
            reasons.append(role + ':not_ready')
        if role == 'api-gateway' and not all(body.get('dependencies', {}).get(k) is True
                                           for k in ('search', 'rec', 'redis', 'minio')):
            reasons.append(role + ':dependencies_not_ready')
    if len(hashes) != 1:
        reasons.append('manifest_hashes_disagree')
    body = external.get('body', {})
    if (external.get('status') != 200 or body.get('catalog_version') != expected_version
            or body.get('status') != 'ok' or body.get('degraded')):
        reasons.append('customer_path_not_ready')
    return {'ready': not reasons, 'expected_version': expected_version, 'reasons': reasons}


def external_health(url, auth=None):
    import httpx
    try:
        response = httpx.get(url + '/health', auth=auth, timeout=HTTP_TIMEOUT_SECONDS, trust_env=False)
        return {'status': response.status_code, 'body': response.json()}
    except (httpx.HTTPError, ValueError) as error:
        return {'status': None, 'error_type': type(error).__name__}
