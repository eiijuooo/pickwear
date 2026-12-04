"""Only isolated process configuration; no persistent environment mutation."""
from .audit import OUT, read, sha


def candidate_environment():
    artifacts = OUT / 'artifacts'
    label = artifacts / 'style-label-candidate.json'
    color = artifacts / 'search-color-candidate.json'
    presentation = artifacts / 'product-presentation-candidate.json'
    return {'CATALOG_RUNTIME': 'isolated', 'STYLE_V2_ENABLED': '1', 'STYLE_RUNTIME': 'isolated',
        'STYLE_ALLOW_REVIEW': '1', 'STYLE_LABEL_PATH': str(label),
        'STYLE_LABEL_SHA256': sha(label), 'STYLE_LABEL_VERSION': read(label)['label_version'],
        'STYLE_LABEL_DELTA_PATH': '', 'STYLE_RANK_BONUS': '0.02',
        'SEARCH_COLOR_RUNTIME': 'isolated', 'SEARCH_COLOR_REVIEW_PATH': str(color),
        'SEARCH_COLOR_SHA256': sha(color), 'PRODUCT_PRESENTATION_RUNTIME': 'isolated',
        'PRODUCT_PRESENTATION_PATH': str(presentation), 'PRODUCT_PRESENTATION_SHA256': sha(presentation),
        'AI_DISABLED': '1', 'ACCOUNT_AUTH_ENABLED': '0', 'OUTFIT_SELECTION_POLICY': 'complete-first-v1'}
