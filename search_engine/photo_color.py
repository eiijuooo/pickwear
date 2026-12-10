"""Optional, additive photo-color ranking. It never invents an image category."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
from common.photo_search_policy import enabled, FLAG

CONFIG_PATH = Path(__file__).with_name('photo_color_families.json')
MAX_BONUS = 0.10
MULTI_OPTION = re.compile(r'(?<!\d)(?:[2-9]|[1-9]\d+)\s*(?:colou?rs?\b|col\b|컬러|색상)', re.I)
BRACKETS = re.compile(r'\[([^\]]+)\]|\(([^)]+)\)')


def settings():
    raw = CONFIG_PATH.read_bytes()
    config = json.loads(raw)
    bonus = config['bonus']
    if not isinstance(bonus, (int, float)) or not math.isfinite(bonus) or not 0 <= bonus <= MAX_BONUS:
        raise ValueError('photo_color_bonus_out_of_range')
    if config['embedding_input'] != 'original':
        raise ValueError('cropped_embedding_not_validated')
    sem=config.get('semantic',{})
    if sem:
        for key in ('exact_color_bonus','family_color_bonus','neckline_bonus'):
            if not isinstance(sem[key],(int,float)) or not math.isfinite(sem[key]) or not 0<=sem[key]<=MAX_BONUS:
                raise ValueError('photo_semantic_bonus_out_of_range')
        if not 0<=sem['neck_conflict_color_factor']<=1 or not 0<=sem['unknown_neck_color_factor']<=1 or not 150<=sem['candidate_limit']<=600:
            raise ValueError('photo_semantic_limits_out_of_range')
    config['sha256'] = hashlib.sha256(raw).hexdigest()
    return config


def families(text, config):
    text = re.sub(r'[_\-]', ' ', str(text).casefold())
    found = set()
    # Specific phrases consume their range before generic blue/gray aliases.
    aliases = sorted(((alias, key) for key, row in config['families'].items()
                      for alias in row['aliases']), key=lambda pair: -len(pair[0]))
    for alias, key in aliases:
        pattern = re.compile(r'(?<![a-z가-힣])' + re.escape(alias) + r'(?![a-z가-힣])')
        if pattern.search(text):
            found.add(key)
            text = pattern.sub(' ', text)
    return found


def product_family(item, config):
    if 'color_mismatch' in item.get('curation_reasons', []):
        return {'family': None, 'reason': 'registered_color_unreliable'}
    name = item.get('name', '')
    if MULTI_OPTION.search(name):
        return {'family': None, 'reason': 'multiple_options_not_resolved'}
    registered = families(item.get('color') or item.get('color_main') or '', config)
    bracketed = set().union(*(families(a or b, config) for a, b in BRACKETS.findall(name)))
    combined = registered | bracketed
    # A specific name can refine gray/blue, but cannot overrule a conflicting color.
    for generic, specific in (('gray', 'charcoal'), ('blue', 'navy')):
        if generic in combined and specific in combined:
            combined.remove(generic)
    if len(combined) != 1:
        return {'family': None, 'reason': 'conflicting_colors' if combined else 'color_missing'}
    return {'family': next(iter(combined)), 'reason': 'registered_and_bracket_color',
            'registered': sorted(registered), 'bracketed': sorted(bracketed)}


def ranking_context(observation, parsed, used, modes):
    if not observation:
        return None
    value = {**observation, 'applied': False, 'matched_candidates': 0,
             'category': {'value': None, 'status': 'not_observed'},
             'text_categories': parsed.get('categories_l2', []),
             'category_filter_applied': False, 'color_filter_applied': False}
    if 'image' not in used:
        value['ranking_status'] = 'photo_vector_not_used'
    elif parsed.get('colors') or parsed.get('excluded_colors') or parsed.get('condition_conflicts'):
        value['ranking_status'] = 'explicit_text_color_priority'
    elif modes['COLOR_MAIN'] == 'off':
        value['ranking_status'] = 'color_attribute_disabled'
    elif observation['status'] != 'estimated':
        value['ranking_status'] = 'photo_color_uncertain'
    else:
        value['ranking_status'] = 'ready'
    return value


def contribution(item, context, config):
    if not context or context['ranking_status'] != 'ready':
        return 0.0, None
    evidence = product_family(item, config)
    matched = evidence['family'] == context.get('family')
    return (config['bonus'] if matched else 0.0), evidence
