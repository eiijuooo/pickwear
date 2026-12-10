"""Opt-in r4 sale-unit admission. Brand, colour and style labels are not inputs."""
import re

VERSION = 'general-clothing-eligibility-20261208-r4'
STAGES = ('search', 'recommend', 'outfit', 'swap', 'anchor', 'label')
MIN_PACK = 2
MAX_PACK = 99
COUNT = re.compile(r'(?<!\d)([2-9]\d?)\s*[- ]?\s*(?:팩|packs?|pcs)(?![a-z])', re.I)
PLUS = re.compile(r'(?<!\d)([1-9])\s*\+\s*([1-9])(?!\d)')
PACK_SET = re.compile(r'\bset\b|세트', re.I)
MIXED = re.compile(r'증정|사은품|free\s*(?:crop|cropped)|반팔.*롱\s*슬리브|긴팔.*반팔', re.I)
COMPRESSION = re.compile(r'컴프레션|(?<![a-z])compression(?![a-z])', re.I)
YOGA_WEAR = re.compile(r'요가복|필라테스복|요가\s*웨어|(?<![a-z])yoga\s*(?:wear|leggings)(?![a-z])', re.I)
BIKER_SHORTS = re.compile(r'바이커\s*(?:쇼츠|숏츠)|(?<![a-z])biker\s*shorts?(?![a-z])', re.I)
LAYERED = re.compile(r'레이어|스커트|치마', re.I)
MESSAGES = {
    'dedicated_compression': '컴프레션으로 판매되는 밀착 기능복: 일반 코디 대상에서 제외',
    'dedicated_yoga': '요가복·필라테스복으로 명시된 판매 상품: 일반 코디 대상에서 제외',
    'biker_tights': '밀착형 바이커 쇼츠 판매 품목: 일반 하의 코디 대상에서 제외',
    'special_use_review': '요가 품목 또는 레이어드 바이커 쇼츠의 일반 의류 겸용 여부 확인 필요',
    'multipack_search_only': '팩 전체 가격으로 검색만 제공하며 낱벌 추천·코디·교체·고정에서는 제외',
}


def specific(item):
    name = str(item.get('name') or '')
    category = str(item.get('sub_category_raw') or '')
    if COMPRESSION.search(name) and item.get('slot') in ('top', 'bottom'):
        return 'excluded', 'dedicated_compression', COMPRESSION.search(name).group()
    if YOGA_WEAR.search(name):
        return 'excluded', 'dedicated_yoga', YOGA_WEAR.search(name).group()
    if item.get('slot') == 'bottom' and BIKER_SHORTS.search(name + ' ' + category):
        if LAYERED.search(name):
            return 'review', 'special_use_review', name
        return 'excluded', 'biker_tights', BIKER_SHORTS.search(name + ' ' + category).group()
    if category.strip() in ('런닝', '런닝셔츠'):
        return 'review', 'special_use_review', category
    if category.strip() in ('요가팬츠', '요가복', '필라테스복', '피트니스탑'):
        return 'review', 'special_use_review', category
    return None


def classify(item, base_classify, base_version):
    old = base_classify(item, base_version)
    result = dict(old, policy_version=VERSION)
    count = None
    # Reconsider only the pack reason, never another pre-existing exclusion.
    if old['reason'] == 'multipack':
        name = str(item.get('name') or '')
        match = COUNT.search(name)
        pair = PLUS.search(name)
        count = int(match[1]) if match else sum(map(int, pair.groups())) if pair else None
        if not count or not MIN_PACK <= count <= MAX_PACK or MIXED.search(name):
            return dict(result, status='review', reason='sale_unit_uncertain',
                        message='팩 수량 또는 혼합 판매 구성을 확인해야 함')
        residual = PACK_SET.sub('', PLUS.sub('', COUNT.sub('', name)))
        remaining = dict(item, name=residual, is_bundle=False)
        remaining['curation_reasons'] = [v for v in item.get('curation_reasons', []) if v != 'bundle']
        other = base_classify(remaining, base_version)
        if other['status'] != 'eligible':
            return dict(other, policy_version=VERSION)
        result = dict(result, status='eligible', reason='multipack_search_only',
                      message=MESSAGES['multipack_search_only'], purchase_count=count)
    if result['status'] == 'eligible':
        extra = specific(item)
        if extra:
            state, reason, matched = extra
            result.update(status=state, reason=reason, message=MESSAGES[reason], matched_text=matched)
            result.pop('purchase_count', None)
    return result


def stages(decision):
    available = decision['status'] == 'eligible'
    return {name: available and (decision['reason'] != 'multipack_search_only' or name == 'search')
            for name in STAGES}


def allowed(item, stage):
    """Old catalogues carry no stage overlay and retain their old behaviour."""
    return item.get('service_eligibility', {}).get('stages', {}).get(stage, True)


def attach(catalog, admitted, decisions, availability=None):
    for key, item in catalog.items.items():
        decision = decisions[key]
        expected = stages(decision)
        if admitted[key].get('stages') != expected:
            raise ValueError('catalog_stage_policy_mismatch')
        item['service_eligibility'] = {'policy_version': decision['policy_version'], 'stages': expected,
                                       'reason': decision['reason'], 'message': decision['message']}
        if decision['reason'] == 'multipack_search_only':
            item['purchase_unit'] = {'kind': 'multipack', 'count': decision['purchase_count'],
                'price_scope': 'whole_purchase', 'outfit_eligible': False,
                'basis': 'registered_sale_title_and_whole_catalog_price'}
    for key, record in (availability or {}).items():
        item = catalog.items.get(key)
        if (not item or record.get('item_id') != key or record.get('product_url') != item.get('product_url')
                or record.get('name') != item.get('name') or record.get('status') not in ('sold_out', 'sale_ended')
                or not record.get('checked_at') or len(record.get('evidence_sha256', '')) != 64):
            raise ValueError('catalog_availability_binding_mismatch')
        item['sale_availability'] = record
        item['service_eligibility'].update(reason='temporarily_unavailable',
            message='확인 당시 판매처 품절·판매 종료로 새 구매 후보에서 제외. 과거 저장본은 유지됩니다.')
        item['service_eligibility']['stages'] = {name: name == 'label' and stages(decisions[key])[name] for name in STAGES}

