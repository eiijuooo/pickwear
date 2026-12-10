"""Runtime admission of preserved v6 observations, not new image inference."""
import hashlib
import json
from common.style_reobservation_source import REVISION_VALIDATORS

REOBSERVATION_CONTRACT = 'visible-target-features-v7-reobserve-20261208-r1'
REOBSERVATION_VALIDATION = 'target-visibility-guard-v6-r4-reobserve-r1'
SUPPORTED_CONTRACTS = {'visible-target-features-v6', 'visible-target-features-v6-r3', REOBSERVATION_CONTRACT, *REVISION_VALIDATORS}
VALIDATION_VERSION = 'target-visibility-guard-v6-r4'
PROJECTION = 'v6-target-features-checked-r4'
TARGET_FIELDS = {'status', 'kind', 'view', 'outline_visible', 'surface_visible', 'closure_visible', 'description'}
TARGET_KINDS = {'tshirt', 'sweat_hoodie', 'shirt_blouse', 'knit', 'jacket_coat', 'pants', 'other', 'uncertain'}
SILHOUETTE = ('regular_outline', 'oversized_outline', 'straight_work_cut')
UPPER_ONLY = ('tshirt_structure', 'shirt_structure', 'lapel_tailoring', 'zip_standcollar', 'rounded_collar')
HINT_FIELDS = ('category_l1', 'category_l2', 'sub_category_raw', 'color')
MAX_DESCRIPTION = 180


def feature_source(record, label, item):
    """Return the unchanged feature map, only when the full observation passes."""
    binding = record.get('binding', {})
    if binding.get('contract_version') not in SUPPORTED_CONTRACTS:
        raise ValueError('unsupported_target_observation_contract')
    expected_validation = REVISION_VALIDATORS.get(binding.get('contract_version'),
        REOBSERVATION_VALIDATION if binding.get('contract_version') == REOBSERVATION_CONTRACT else VALIDATION_VERSION)
    if label.get('projection') != PROJECTION or label.get('validation_version') != expected_validation:
        raise ValueError('target_observation_validation_not_pinned')
    value = record.get('value')
    if not isinstance(value, dict) or set(value) != {'target', 'features'}:
        raise ValueError('target_observation_fields_invalid')
    target, obs = value['target'], value['features']
    if (not isinstance(target, dict) or set(target) != TARGET_FIELDS
            or target.get('status') != 'identified' or target.get('kind') not in TARGET_KINDS - {'uncertain'}
            or target.get('view') != 'whole' or not isinstance(obs, dict)
            or any(type(target.get(k)) is not bool for k in ('outline_visible', 'surface_visible', 'closure_visible'))
            or not isinstance(target.get('description'), str) or not target['description'].strip()
            or len(target['description']) > MAX_DESCRIPTION):
        raise ValueError('target_observation_held')
    hint = {k:item.get(k) for k in HINT_FIELDS}
    hint_sha = hashlib.sha256(json.dumps(hint, sort_keys=True, ensure_ascii=False,
                                        separators=(',', ':')).encode()).hexdigest()
    if binding.get('target_hint_sha256') != hint_sha:
        raise ValueError('target_hint_catalog_mismatch')
    if not target['outline_visible'] and any(obs.get(k) != 'unobservable' for k in SILHOUETTE):
        raise ValueError('target_outline_unverified')
    if not target['closure_visible'] and obs.get('concealed_closure') != 'unobservable':
        raise ValueError('target_closure_unverified')
    if not target['surface_visible'] and any(obs.get(k) != 'unobservable' for k in ('plain_surface','soft_drape')):
        raise ValueError('target_surface_unverified')
    slot = hint['category_l1']
    present = {k for k,v in obs.items() if v == 'present'}
    if (slot == 'pants') != (target['kind'] == 'pants'):
        raise ValueError('target_catalog_slot_mismatch')
    if slot == 'pants':
        if 'concealed_closure' in present:
            raise ValueError('pants_concealed_closure_requires_specific_visual_evidence')
        if present.intersection(UPPER_ONLY) or 'sweat_structure' in present:
            raise ValueError('pants_feature_scope_unverified')
    elif 'pressed_line' in present:
        raise ValueError('upper_pants_feature_contamination')
    if target['kind'] == 'shirt_blouse' and 'tshirt_structure' in present:
        raise ValueError('shirt_inner_or_polo_feature_scope_unverified')
    if hint['category_l2'] == '플리스/무스탕' and 'denim_structure' in present:
        raise ValueError('fleece_denim_feature_conflict')
    if label.get('state') == 'neutral_basic' and not (target['outline_visible'] and target['surface_visible']):
        raise ValueError('neutral_evidence_incomplete')
    if label.get('target_observation') != target:
        raise ValueError('target_observation_source_mismatch')
    return obs
