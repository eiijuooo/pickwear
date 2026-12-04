"""Compatibility helper: supported exclusions are no longer unsupported."""
from search_engine.query_parser import parse_query


def unsupported_conditions(raw):
    return parse_query(raw).get('color_notices', [])
