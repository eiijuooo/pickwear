"""Opt-in, image-bound search families. Never overwrite the registered color."""
import hashlib
import json
import os
from pathlib import Path
from common.style_artifact import digest, unique

REGISTERED_VERSION = 'registered-color-v1'
ALLOWED_COLORS = {'black','white','gray','beige','brown','navy','blue','green','khaki',
                  'red','pink','yellow','purple','orange','multi'}


def colors(item):
    evidence = item.get('search_color_evidence', {})
    return {item.get('color')} | set(evidence.get('additional_search_colors', []))


def load(catalog):
    catalog.search_color_version = REGISTERED_VERSION
    path = os.environ.get('SEARCH_COLOR_REVIEW_PATH')
    if not path:
        return
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw, object_pairs_hook=unique)
    isolated = os.environ.get('SEARCH_COLOR_RUNTIME') == 'isolated'
    if doc.get('approved') is not True and not (isolated and doc.get('approved') is False):
        raise ValueError('unapproved_search_color_artifact')
    if doc.get('approved') and not doc.get('approval_id'):
        raise ValueError('search_color_approval_missing')
    if (os.environ.get('SEARCH_COLOR_SHA256') != sha
            or doc.get('catalog_version') != catalog.version
            or doc.get('catalog_manifest_sha256') != digest(catalog.manifest)
            or not doc.get('version')):
        raise ValueError('search_color_version_or_digest_mismatch')
    entries = doc.get('entries')
    if not isinstance(entries, dict):
        raise ValueError('search_color_entries_missing')
    admitted = {}
    for key, row in entries.items():
        item = catalog.items.get(key)
        aliases = row.get('additional_search_colors')
        if (not item or row.get('item_id') != key
                or row.get('source_image_url') != item.get('source_image_url')
                or row.get('registered_color') != item.get('color')
                or 'color_mismatch' in item.get('curation_reasons', [])
                or not isinstance(aliases, list) or not aliases or len(aliases) != len(set(aliases))
                or not set(aliases) <= ALLOWED_COLORS or item['color'] in aliases
                or any(not isinstance(row.get(k),str) or len(row[k]) != 64
                       for k in ('image_sha256','review_record_sha256'))):
            raise ValueError('search_color_item_or_image_mismatch')
        admitted[key] = {'registered_color': item['color'], 'additional_search_colors': aliases,
                         'version':doc['version'], 'basis':'individually_reviewed_image_search_family'}
    # All-or-nothing admission; the catalog snapshot and original attributes stay untouched.
    for key, evidence in admitted.items():
        catalog.items[key]['search_color_evidence'] = evidence
    catalog.search_color_version = doc['version'] + '@' + sha[:12]


def conditions(catalog, parsed, candidates):
    if getattr(catalog, 'search_color_version', REGISTERED_VERSION) == REGISTERED_VERSION:
        return {}
    if not (parsed.get('colors') or parsed.get('excluded_colors')):
        return {}
    return {'color_basis':'registered_main_and_reviewed_item_family',
            'color_policy_version':catalog.search_color_version,
            'reviewed_candidate_ids':[r['item_id'] for r in candidates
                if catalog.items[r['item_id']].get('search_color_evidence')]}
