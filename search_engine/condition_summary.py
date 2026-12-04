"""Metadata describing the existing Q6 decisions, never a scoring policy."""
from search_engine.color_intent import CONTRACT


def condition_summary(parsed, modes, gender, use_gender, use_season, joint_applied, strict=False):
    filters, ranking, ignored = {}, {}, {}
    for field in ('price_min', 'price_max'):
        if parsed.get(field) is not None:
            filters[field] = parsed[field]
    if use_gender:
        filters['gender'] = gender
    if use_season:
        filters['season'] = parsed['season']
    if parsed.get('excluded_colors'):
        filters['excluded_colors'] = parsed['excluded_colors']
    kind = ('categories_l2' if parsed['categories_l2'] and modes['SUB_CATEGORY'] != 'off'
            else 'category_l1')
    mode_for = {'categories_l2': 'SUB_CATEGORY', 'category_l1': 'CATEGORY',
                'colors': 'COLOR_MAIN', 'fit': 'FIT', 'season': 'SEASON', 'gender': 'GENDER'}
    for field, mode_name in mode_for.items():
        value = gender if field == 'gender' else parsed.get(field)
        if not value:
            continue
        mode = modes[mode_name]
        if mode == 'off':
            ignored[field] = value
        elif field in (kind, 'colors', 'fit') or field == 'season' and mode == 'soft':
            ranking[field] = value
    if joint_applied:
        for field in (kind, 'colors'):
            if parsed.get(field):filters[field] = parsed[field]
    if strict:
        for field in (kind, 'colors', 'fit'):
            if parsed.get(field):
                filters[field] = parsed[field]
                ignored.pop(field, None)
        if use_gender:ignored.pop('gender', None)
    result = {'filters': filters, 'ranking': ranking, 'ignored': ignored, 'color_contract': CONTRACT}
    sources = parsed.get('sources', {})
    result['ai_applied'] = {kind: {key: value for key, value in values.items() if sources.get(key) == 'llm'}
                            for kind, values in (('filters', filters), ('ranking', ranking))}
    if parsed.get('color_notices'):
        result['unsupported'] = parsed['color_notices']
    if parsed.get('condition_conflicts'):
        result['conflicts'] = parsed['condition_conflicts']
    if parsed.get('excluded_colors'):
        result['color_basis'] = 'verified_catalog_main_color; unknown/mismatch excluded; not every visible accent color'
    return result
