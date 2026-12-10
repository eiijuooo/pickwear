"""Bind runtime catalog rows to the full eligibility audit and immutable sources."""
import hashlib
import json

from common.catalog_eligibility import SUPPORTED_POLICIES, classify
from common.style_artifact import digest, unique

ARTIFACT_NAME = 'eligibility.json'


def row_hash(item):
    return digest(json.loads(json.dumps(item, default=lambda v: v.isoformat())))


def load(catalog, folder):
    catalog.eligibility_blocked = {}
    catalog.eligibility_label_sources = {}
    meta = catalog.manifest.get('eligibility')
    if not meta:
        return  # Previously published versions remain valid rollback targets.
    body = (folder / ARTIFACT_NAME).read_bytes()
    doc = json.loads(body, object_pairs_hook=unique)
    policy_version = doc.get('policy_version')
    if (policy_version not in SUPPORTED_POLICIES or meta.get('policy_version') != policy_version
            or hashlib.sha256(body).hexdigest() != meta.get('sha256')
            or doc.get('catalog_version') != catalog.version):
        raise ValueError('catalog_eligibility_artifact_mismatch')
    admitted, blocked = doc.get('eligible', {}), doc.get('blocked', {})
    if (set(admitted) != set(catalog.items) or set(admitted) & set(blocked)
            or len(admitted) + len(blocked) != doc.get('original_count')):
        raise ValueError('catalog_eligibility_partition_mismatch')
    decisions = {}
    for key, item in catalog.items.items():
        decisions[key] = classify(item, policy_version)
        if row_hash(item) != admitted[key].get('current_row_sha256') or decisions[key]['status'] != 'eligible':
            raise ValueError('ineligible_or_changed_catalog_item')
    # Validate row identities before presentation overlays add runtime-only fields.
    catalog.eligibility_blocked = blocked
    catalog.eligibility_label_sources = doc.get('inherited_labels', {})
    catalog.eligibility_base_version = doc['source_catalog']
    catalog.eligibility_version = policy_version + '@' + meta['sha256'][:12]
    from common.catalog_stages import VERSION, attach
    from common.catalog_exercise import VERSION as EXERCISE_VERSION
    if policy_version in (VERSION, EXERCISE_VERSION):
        attach(catalog, admitted, decisions, doc.get('availability'))


def inherited_observation(catalog, key, label, binding):
    source = getattr(catalog, 'eligibility_label_sources', {}).get(key)
    return bool(source and key in catalog.items
                and binding.get('catalog_version') == source.get('source_catalog', getattr(catalog, 'eligibility_base_version', None))
                and source.get('label_sha256') == digest(label)
                and source.get('source_image_url') == catalog.items[key].get('source_image_url'))
