from tools.railway_quality.paths import *

OUT = ROOT / 'output/outfit-completeness-20261201'
RELEASE = ROOT / 'output/railway-quality-release-20261201'
ARTIFACTS = RELEASE / 'release-data'
BASE_BACKEND = 'b0f8fe2df02ede4b550bdcd0db8dcb803e7afd6b'
BASE_FRONTEND = '15fdfc5ab5dbf20250b27730e36da7853fc55a54'


def published_environment():
    receipt=read(RELEASE/'publication-receipt.json')
    labels=ARTIFACTS/'style-label-release.json'
    return {'STYLE_V2_ENABLED':'1','STYLE_RUNTIME':'production',
        'STYLE_LABEL_PATH':str(labels),'STYLE_LABEL_SHA256':receipt['artifacts'][labels.name],
        'STYLE_LABEL_VERSION':read(labels)['label_version'],'STYLE_RANK_BONUS':'0.02',
        'STYLE_LABEL_DELTA_PATH':'',
        'SEARCH_COLOR_RUNTIME':'production','SEARCH_COLOR_REVIEW_PATH':str(ARTIFACTS/'search-color-release.json'),
        'SEARCH_COLOR_SHA256':receipt['artifacts']['search-color-release.json'],
        'PRODUCT_PRESENTATION_RUNTIME':'production','PRODUCT_PRESENTATION_PATH':str(ARTIFACTS/'product-presentation-release.json'),
        'PRODUCT_PRESENTATION_SHA256':receipt['artifacts']['product-presentation-release.json']}
