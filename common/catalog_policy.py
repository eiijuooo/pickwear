"""V1 policy identity; no change to stored user ratios or AI embedding caches."""
POLICY_VERSION = 'v1-no-newness-20261119'
LEGACY_SIGNAL_FIELDS = ('freshness_weight', 'newness_pref')
DERIVED_SIGNAL_FIELDS = ('item_age_days', 'is_new_item')
