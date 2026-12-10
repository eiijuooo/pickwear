"""Fail-closed label admission. Review data is never a publication approval."""
import hashlib
import json
import os
from pathlib import Path

FIXTURE_SCOPE = 'test_fixture_not_ai_quality'
REVIEW_SCOPE = 'ai_review_candidate_not_published'
RELEASE_SCOPE = 'published_partial_ai_labels'
STATES = {'present', 'absent', 'unobservable'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate_artifact_key')
        out[key] = value
    return out


def load(path, catalog, definition, calculate, _delta=None):
    raw = Path(path).read_bytes()
    artifact = json.loads(raw, object_pairs_hook=unique)
    file_sha = hashlib.sha256(raw).hexdigest()
    fixture = artifact.get('scope') == FIXTURE_SCOPE
    review = artifact.get('scope') == REVIEW_SCOPE
    rebased = artifact.get('scope') == 'catalog_rebase_candidate'
    if _delta and (not review or artifact.get('base_release_sha256') != _delta['base']):
        raise ValueError('style_delta_base_mismatch')
    isolated = os.environ.get('STYLE_RUNTIME') == 'isolated'
    if fixture:
        if not isolated or os.environ.get('STYLE_ALLOW_FIXTURE') != '1':
            raise ValueError('style_fixture_forbidden')
    elif review or rebased:
        if not isolated or os.environ.get('STYLE_ALLOW_REVIEW') != '1':
            raise ValueError('unpublished_style_candidate_forbidden')
        if artifact.get('publication_policy', {}).get('approved') is not False:
            raise ValueError('review_candidate_cannot_claim_publication')
    elif (artifact.get('scope') != RELEASE_SCOPE or artifact.get('test_only')
          or artifact.get('publication_policy', {}).get('approved') is not True
          or not artifact.get('publication_policy', {}).get('approval_id')):
        raise ValueError('automatic_publication_policy_not_approved')
    if (artifact.get('catalog_version') != catalog.version
            or artifact.get('policy_version') != definition['version']):
        raise ValueError('style_artifact_version_mismatch')
    if not fixture:
        expected_sha=_delta['sha'] if _delta else os.environ.get('STYLE_LABEL_SHA256')
        expected_version=_delta['version'] if _delta else os.environ.get('STYLE_LABEL_VERSION')
        if (expected_sha != file_sha or expected_version != artifact.get('label_version')):
            raise ValueError('style_artifact_digest_or_version_mismatch')
        if artifact.get('policy_sha256') != digest(definition):
            raise ValueError('style_policy_hash_mismatch')
        if artifact.get('catalog_manifest_sha256') != digest(catalog.manifest):
            raise ValueError('style_catalog_manifest_hash_mismatch')
    labels = artifact.get('items')
    if not isinstance(labels, dict):
        raise ValueError('style_items_missing')
    held = artifact.get('held', {})
    if not isinstance(held, dict) or any(k not in catalog.items or k in labels for k in held):
        raise ValueError('held_item_identity_or_publication_conflict')
    required = {f for s in definition['styles'] for f in s['strong'] + s['support'] + s['counter']} | set(definition.get('observation_only', []))
    style_keys = {s['key'] for s in definition['styles']}
    for key, label in labels.items():
        if key not in catalog.items or label.get('item_id') != key:
            raise ValueError('style_item_identity_mismatch')
        if set(label.get('styles', {})) != style_keys:
            raise ValueError('style_keys_missing')
        if fixture:
            if label.get('publication') != 'fixture':
                raise ValueError('mixed_fixture_source')
            continue
        expected_states = ('review_candidate',) if review else ('accepted_auto', 'accepted_human')
        if label.get('publication') not in expected_states or label.get('test_only'):
            raise ValueError('held_label_cannot_be_published')
        if (label.get('automatic_validation') != 'passed'
                or label.get('state') == 'undeterminable' or label.get('hold_reasons')):
            raise ValueError('unverified_label_cannot_be_published')
        obs = label.get('observations')
        if not isinstance(obs, dict) or set(obs) != required or any(v not in STATES for v in obs.values()):
            raise ValueError('observation_contract_invalid')
        for a, b in (('plain_surface', 'large_graphic'), ('regular_outline', 'oversized_outline'),
                     ('cargo_pockets', 'utility_pockets'), ('knit_structure', 'sweat_structure')):
            if obs.get(a) == obs.get(b) == 'present':
                raise ValueError('contradictory_observations')
        calculated = calculate(obs, definition)
        if any(calculated[k] != label.get(k) for k in ('styles', 'state', 'labels')):
            raise ValueError('label_calculation_mismatch')
        is_human = label.get('publication') == 'accepted_human'
        if is_human and (not label.get('human_review_id') or label.get('human_status') != 'reviewed'):
            raise ValueError('human_review_identity_missing')
        if not is_human and label.get('human_status') != 'unreviewed':
            raise ValueError('automatic_label_cannot_claim_human_review')
        source = artifact.get('source_records', {}).get(label.get('raw_sha256'))
        if not isinstance(source, str) or hashlib.sha256(source.encode()).hexdigest() != label['raw_sha256']:
            raise ValueError('style_raw_source_hash_mismatch')
        record = json.loads(source, object_pairs_hook=unique)
        from common.style_reobservation_source import CONTRACTS, verify as verify_reobservation
        if record.get('binding',{}).get('contract_version') in CONTRACTS:
            verify_reobservation(record,digest(definition))
        from common.style_expanded_source import CONTRACTS as EXPANDED, verify as verify_expanded
        if record.get('binding',{}).get('contract_version') in EXPANDED:
            verify_expanded(record,digest(definition))
        from common.style_recovery_source import CONTRACTS as RECOVERY
        if record.get('binding',{}).get('contract_version') in RECOVERY:
            from common.style_recovery_source import verify as verify_recovery
            verify_recovery(record,digest(definition))
        binding = record.get('binding', {})
        source_obs = record.get('value', {})
        if str(binding.get('contract_version', '')).startswith('visible-target-features-'):
            if binding.get('contract_version') in RECOVERY:
                from common.style_recovery_source import feature_source
            elif binding.get('contract_version') in EXPANDED:
                from common.style_expanded_source import feature_source
            else:
                from common.style_observation_admission import feature_source
            source_obs = feature_source(record, label, catalog.items[key])
        projected = label.get('projection') == 'v4-to-v5-no-new-positive-evidence'
        if projected:
            old_definition = json.loads((Path(__file__).resolve().parents[1] / 'persona/policies/style-v2-20261130-candidate.json').read_text(encoding='utf8'))
            old_required = {f for s in old_definition['styles'] for f in s['strong'] + s['support'] + s['counter']}
            if (binding.get('contract_version') != 'visible-features-v4' or set(source_obs) != old_required
                    or label.get('source_policy_sha256') != digest(old_definition)):
                raise ValueError('unsupported_observation_projection')
            source_obs = {k: source_obs.get(k, 'unobservable') for k in required}
        original_sha = binding.get('original_image_sha256')
        if projected and not original_sha and not binding.get('input_crop'):
            # Historical uncut observation: the input itself was the original.
            # Require the independently recorded catalog image hash, not a repair
            # of the preserved raw binding.
            original_sha = binding.get('image_sha256')
            if label.get('catalog_image_sha256') != original_sha:
                raise ValueError('legacy_uncut_source_not_verified')
        if not isinstance(original_sha, str) or len(original_sha) != 64:
            raise ValueError('source_original_hash_missing')
        from common.catalog_admission import inherited_observation
        inherited = inherited_observation(catalog, key, label, binding)
        if (record.get('status') != 'ok'   or binding.get('item_id') != key
                or (binding.get('catalog_version') != catalog.version and not inherited)
                or source_obs != obs or label.get('binding') != binding
                or (not projected and binding.get('policy_sha256') != digest(definition))
                or any(not isinstance(binding.get(k), str) or len(binding[k]) != 64
                       for k in ('image_sha256', 'prompt_sha256'))):
            raise ValueError('style_source_identity_or_observation_mismatch')
    return labels, {'label_version': artifact['label_version'] + '@' + file_sha[:12],
        'scope': artifact['scope'], 'artifact_sha256': file_sha,
        'policy_sha256': digest(definition), 'source': 'fixture' if fixture else 'ai_observations',
        'publication_approved': not fixture and not review and not rebased, 'held_item_ids': sorted(held)}


def read_delta(path, catalog, definition, calculate, sha, version, base):
    return load(path,catalog,definition,calculate,{'sha':sha,'version':version,'base':base})
