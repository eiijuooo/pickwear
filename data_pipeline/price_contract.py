"""Offline, evidence-backed price observations. Never fetch a product page."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

SEOUL = timezone(timedelta(hours=9))
DISPLAY_RATE_TOLERANCE = 0.00500001
PRICE_FIELDS = ('price', 'list_price', 'discount_rate', 'price_checked_at')
MAX_OBSERVATIONS = 200
INPUT_SCHEMA = 'manual-price-observations-v1'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def price_values(row):
    return {k: str(row[k]) if isinstance(row.get(k), date) else row.get(k) for k in PRICE_FIELDS}


def last_checked_day(value):
    if not value:
        return None
    text = str(value)
    if len(text) == 10:
        return date.fromisoformat(text)
    moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    # Existing source timestamps are UTC; a new date must not precede their KST day.
    return moment.astimezone(SEOUL).date() if moment.tzinfo else moment.date()


def canonical_url(value):
    p = urlsplit(value)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError('source_url_must_be_plain_https_product_url')
    return p.hostname.lower(), p.path.rstrip('/')


def evidence(row, directory):
    relative = Path(row.get('evidence_file', ''))
    if not str(relative) or relative.is_absolute() or '..' in relative.parts:
        raise ValueError('invalid_evidence_path')
    p = (directory / relative).resolve()
    if not p.is_relative_to(directory.resolve()) or not p.is_file():
        raise ValueError('evidence_missing_or_outside_input_directory')
    actual = digest(p)
    if actual != row.get('evidence_sha256'):
        raise ValueError('evidence_hash_mismatch')
    return {'file': relative.as_posix(), 'sha256': actual}


def make_plan(base, input_path, items, *, today=None):
    input_path = Path(input_path)
    source = load(input_path)
    if source.get('schema') != INPUT_SCHEMA or source.get('base_version') != base.name:
        raise ValueError('input_schema_or_base_version')
    if type(source.get('test_only')) is not bool:
        raise ValueError('test_only_must_be_explicit_boolean')
    observations = source.get('observations', [])
    if not isinstance(observations, list) or not 1 <= len(observations) <= MAX_OBSERVATIONS:
        raise ValueError('observation_count')
    by = {r['item_id']: r for r in items}
    today = today or datetime.now(SEOUL).date()
    seen, changes, failures = set(), [], []
    for row in observations:
        key = row.get('item_id')
        if not isinstance(key, str) or key not in by or key in seen:
            raise ValueError('unknown_duplicate_or_nonstring_id')
        seen.add(key)
        old = price_values(by[key])
        if row.get('status') == 'failed':
            if not row.get('reason'):
                raise ValueError('failed_observation_requires_reason')
            failures.append({'item_id': key, 'retained': old, 'reason': row['reason']})
            continue
        if row.get('status') != 'verified':
            raise ValueError('unverified_observation')
        price, listed, rate = row.get('price'), row.get('list_price'), row.get('discount_rate')
        if type(price) is not int or type(listed) is not int or not 0 < price <= listed:
            raise ValueError('invalid_price_or_list_price')
        if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate < 1:
            raise ValueError('invalid_discount_rate')
        calculated = 1 - price / listed
        if abs(calculated - rate) > DISPLAY_RATE_TOLERANCE:
            raise ValueError('price_discount_mismatch')
        checked = date.fromisoformat(row.get('checked_at', ''))
        previous = last_checked_day(old['price_checked_at'])
        if checked > today or previous and checked < previous:
            raise ValueError('future_or_older_price_check')
        if canonical_url(row.get('source_url', '')) != canonical_url(by[key]['product_url']):
            raise ValueError('source_product_mismatch')
        proof = evidence(row, input_path.parent)
        new = {'price': price, 'list_price': listed, 'discount_rate': calculated, 'price_checked_at': checked.isoformat()}
        changes.append({'item_id': key, 'name': by[key]['name'], 'before': old, 'after': new,
                        'source_url': row['source_url'], 'evidence': proof,
                        'observed_discount_rate': rate, 'changed': old != new})
    manifest = load(base / 'manifest.json')
    if not manifest.get('published') or not manifest.get('consistency', {}).get('passed'):
        raise ValueError('base_not_verified_published')
    return {'schema': 'price-change-plan-v1', 'base_version': base.name,
            'base_manifest_sha256': digest(base / 'manifest.json'),
            'base_items_sha256': digest(base / 'items.parquet'),
            'input_sha256': digest(input_path), 'test_only': source.get('test_only') is True,
            'verification': 'operator supplied evidence; not independent retailer verification',
            'changes': changes, 'failures': failures, 'changed_count': sum(r['changed'] for r in changes)}
