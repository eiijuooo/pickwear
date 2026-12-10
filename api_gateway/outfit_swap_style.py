"""Swap-only ordering by direct evidence within existing seasonal safeguards.

No extra score addition, no outfit V2 activation, no label or eligibility edits.
"""
from collections import defaultdict
from api_gateway.outfit_style_selection import conflicts

VERSION = 'swap-direct-evidence-v1'


def active(params):
    return (params.get('preference_mode') == 'style_v2' and bool(params.get('style_ids'))
            and params.get('_outfit_policy') != 'complete-style-v2')


def order(rows, items, params, priority, modes):
    if not active(params):
        return rows, None
    direct = lambda row: params.get('_style_bonus', {}).get(row['item_id'], 0) > 0
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[priority(items[row['item_id']], params, modes)].append((index, row))
    output = list(rows)
    for group in groups.values():
        base_conflicts = conflicts([group[0][1]['item_id']], items, params.get('season'))
        safe = lambda row: conflicts([row['item_id']], items, params.get('season')) <= base_conflicts
        # Preserve the existing set-score order within both groups. Never move
        # a lower seasonal grade ahead of a higher one for style evidence.
        ranked = sorted(group, key=lambda pair: not (direct(pair[1]) and safe(pair[1])))
        for (position, _), (_, row) in zip(group, ranked):
            output[position] = row
    info = {'policy': VERSION, 'scope': 'current_swap_candidates', 'selected_style_ids': params['style_ids'],
            'candidate_count': len(rows), 'direct_count': sum(map(direct, rows)),
            'same_season_grade': True, 'extra_style_bonus': 0, 'applied': output != rows,
            'reason': 'direct_within_season' if rows and direct(output[0]) else
                      'direct_below_season_priority' if any(map(direct, rows)) else 'no_direct_candidate'}
    if rows:
        info.update(base_id=rows[0]['item_id'], chosen_id=output[0]['item_id'],
                    set_score_delta=output[0]['set_score']-rows[0]['set_score'],
                    price_delta=output[0]['price']-rows[0]['price'])
    return output, info


def candidate_kind(evidence):
    if evidence.get('support', 0) > 0:
        return 'direct'
    if evidence.get('status') == 'neutral_basic':
        return 'neutral'
    if evidence.get('status') in ('style_evidence', 'outside_supported'):
        return 'other_style'
    return 'unconfirmed'
