"""Small A4 wire contract; public ParsedQuery and Q6 scoring stay unchanged."""
import json
import re
from pathlib import Path
from common import ai_gateway
from common.search_terms import L2_PARENT, COLOR_QUERY_TERMS, FIT_TERMS

MAX_ADDITIONS = 6
MAX_UNRESOLVED = 4
MAX_EXPRESSION_LENGTH = 160
PROMPT = Path(__file__).resolve().parents[1] / 'common/prompts/search_intent.txt'
ALLOWED_Q3 = {'categories_l2': set(L2_PARENT), 'colors': set(COLOR_QUERY_TERMS),
              'season': {'spring', 'summer', 'fall', 'winter'}, 'fit': set(FIT_TERMS),
              'preferred_terms': set(L2_PARENT), 'avoid_terms': set(L2_PARENT)}
RELATIVE_FIT = re.compile(r'(?:사진|이것|이거|원본|참고)[^.!?\n]{0,50}(?:보다|비해)[^.!?\n]{0,60}(?:통|핏|폭|너비|좁|넓)[^.!?\n]*')


def unmeasured_fit(parsed):
    match = RELATIVE_FIT.search(parsed.get('raw', ''))
    return match.group(0).strip() if match else ''


def protected_colors(parsed):
    return bool(parsed.get('excluded_colors') or parsed.get('color_notices'))


def request_contract(parsed):
    # Each allowed value appears once, instead of repeating category enums for
    # categories/preferred/avoid. Pair membership is checked again before merge.
    fields = [key for key in ALLOWED_Q3 if not parsed.get(key)
              and not (key == 'fit' and unmeasured_fit(parsed))
              and not (key == 'colors' and protected_colors(parsed))]
    values = sorted(set().union(*(ALLOWED_Q3[key] for key in fields)))
    schema = {'type': 'object', 'additionalProperties': False,
        'required': ['conditions', 'unresolved'], 'properties': {
            'conditions': {'type': 'array', 'maxItems': MAX_ADDITIONS, 'items': {
                'type': 'object', 'additionalProperties': False, 'required': ['field', 'value'],
                'properties': {'field': {'type': 'string', 'enum': fields},
                               'value': {'type': 'string', 'enum': values}}}},
            'unresolved': {'type': 'array', 'maxItems': MAX_UNRESOLVED,
                           'items': {'type': 'string', 'maxLength': MAX_EXPRESSION_LENGTH}}}}
    prompt = PROMPT.read_text(encoding='utf8').strip() + '\n' + json.dumps(
        {'residual': parsed['residual']}, ensure_ascii=False, separators=(',', ':'))
    return prompt, schema


def merge_ai(parsed, value):
    if not isinstance(value, dict):
        raise ai_gateway.AIInvalidOutput('expected_object')
    # The public helper retains the old ParsedQuery-shaped merge contract for
    # callers/tests. Live A4 output must pass the new schema at ai_gateway first.
    additions = value
    if 'conditions' in value:
        additions = {}
        for row in value['conditions']:
            field, candidate = row.get('field'), row.get('value')
            if field not in ALLOWED_Q3 or candidate not in ALLOWED_Q3[field]:
                continue
            if field == 'fit':
                additions.setdefault(field, candidate)
            else:
                additions.setdefault(field, []).append(candidate)
    merged = {**parsed, 'sources': dict(parsed['sources'])}
    for key, allowed in ALLOWED_Q3.items():
        if merged.get(key):
            continue
        if key == 'fit' and unmeasured_fit(parsed):
            continue
        if key == 'colors' and protected_colors(parsed):
            continue
        candidate = additions.get(key)
        if key == 'fit':
            accepted = candidate if isinstance(candidate, str) and candidate in allowed else None
        else:
            accepted = list(dict.fromkeys(v for v in candidate if isinstance(v, str) and v in allowed)) if isinstance(candidate, list) else []
        if accepted:
            merged[key] = accepted
            merged['sources'][key] = 'llm'
    return merged


def interpret(parsed, ai):
    prompt, schema = request_contract(parsed)
    value = ai.complete_json(prompt, schema)
    merged = merge_ai(parsed, value)
    added = {key: merged[key] for key in ALLOWED_Q3
             if not parsed.get(key) and merged.get(key)}
    residual = parsed['residual'].strip()
    supplied = value.get('unresolved')
    # Do not display model-invented user text. Old providers/cache contracts
    # without coverage metadata conservatively retain the original residual.
    valid = isinstance(supplied, list) and all(
        isinstance(v, str) and v.strip() and v in residual for v in supplied)
    unresolved = list(dict.fromkeys(supplied)) if valid else ([residual] if residual else [])
    if not added and residual and not unresolved:
        unresolved = [residual]
    rejected = [row for row in value.get('conditions', [])
                if row.get('field') not in ALLOWED_Q3 or row.get('value') not in ALLOWED_Q3.get(row.get('field'), set())]
    if rejected and residual and residual not in unresolved:
        unresolved = [residual]
    relative = unmeasured_fit(parsed)
    if relative and not any(relative in value for value in unresolved):
        unresolved.append(relative)
    unresolved = [value for value in unresolved if not any(
        value != other and value in other for other in unresolved)]
    return merged, {'added_conditions': added, 'unresolved': unresolved,
                    'unsupported_comparisons': [relative] if relative else [],
                    'prompt_bytes': len(prompt.encode()),
                    'schema_bytes': len(json.dumps(schema, ensure_ascii=False, separators=(',', ':')).encode()),
                    'contract': 'search-intent-v2', 'rejected_condition_count': len(rejected)}
