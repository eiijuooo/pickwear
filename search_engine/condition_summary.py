"""Metadata describing the existing Q6 decisions, never a scoring policy."""


def condition_summary(parsed, modes, gender, use_gender, use_season, joint_applied):
    filters, ranking, ignored = {}, {}, {}
    for field in ('price_min', 'price_max'):
        if parsed.get(field) is not None:
            filters[field] = parsed[field]
    if use_gender:
        filters['gender'] = gender
    if use_season:
        filters['season'] = parsed['season']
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
        filters[kind] = parsed[kind]
        filters['colors'] = parsed['colors']
    return {'filters': filters, 'ranking': ranking, 'ignored': ignored}
