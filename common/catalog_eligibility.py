"""Deterministic sale-item admission; no image inference and no fuzzy substrings.

An eligibility decision is independent of a style label. Uncertain sale units are
quarantined, never converted into an observed garment or an approved style.
"""
import re

POLICY_VERSION = 'general-clothing-eligibility-20261203-r3'
LEGACY_POLICY_VERSION = 'general-clothing-eligibility-20261203-r2'
from common.catalog_stages import VERSION as STAGE_POLICY_VERSION
from common.catalog_exercise import VERSION as EXERCISE_POLICY_VERSION
SUPPORTED_POLICIES = frozenset((POLICY_VERSION, LEGACY_POLICY_VERSION, STAGE_POLICY_VERSION, EXERCISE_POLICY_VERSION))
SERVICE_STATUSES = frozenset(('approved', 'flagged'))
SLOTS = frozenset(('top', 'bottom', 'outer'))
REASONS = {
    'source_rejected': '기존 큐레이션 제외 또는 사용 가능한 상품 이미지 없음',
    'bra_underwear': '브라·스포츠브라·브라렛 판매 상품',
    'underwear': '속옷·보정속옷·내복 전용 판매 상품',
    'leggings': '이번 일반 상하의 코디 범위에서 제외한 레깅스·하체 타이즈 판매 상품',
    'swimwear': '수영 전용 판매 상품',
    'whole_body': '현재 상의·하의·아우터 단품 슬롯으로 표현할 수 없는 일체형 상품',
    'multipack': '다팩 전체 판매가만 있고 개별 구매 단위·가격이 분리되지 않음',
    'multi_garment_set': '복수 의류 세트의 개별 구매 단위·가격이 분리되지 않음',
    'sale_unit_uncertain': '단품·세트·부속 구성의 실제 판매 단위를 확인해야 함',
    'underwear_or_outerwear': '속옷 전용인지 일반 겉옷으로 판매되는지 확인 필요',
    'special_use_uncertain': '수영·전용 기능복과 일반 의류 겸용 여부 확인 필요',
    'slot_uncertain': '현재 지원 슬롯과 실제 판매 품목의 대응 확인 필요',
    'legacy_curation_uncertain': '기존 품목 불일치·미매핑 사유를 확인해야 함',
    'single_garment': '지원 슬롯의 일반 의류이며 판매 구성 제외 근거 없음',
    'bundle_substring_false_positive': 'set이 상품 단어 일부인 기존 다팩 판정 오탐',
}
BRA_CATEGORY = re.compile(r'^(?:브라|스포츠\s*브라|브라렛|브래지어|브래지어/브라렛)$', re.I)
BRA = re.compile(r'(?<![가-힣a-z])(?:스포츠\s*브라|브라렛|브래지어|노와이어\s*브라|와이어\s*브라|풀샷브라|sports?\s*bra|bralette|brassiere)(?![a-z])', re.I)
UNDERWEAR = re.compile(r'팬티|드로[우]?즈|보정\s*속옷|속옷|내복|언더웨어|언더셔츠|(?<![a-z])(?:underwear|briefs|boxer\s*briefs|shapewear)(?![a-z])', re.I)
SWIM = re.compile(r'수영복|비키니|래[쉬시]\s*가드|(?<![a-z])(?:swimsuit|bikini|rash\s*guard)(?![a-z])', re.I)
BODY = re.compile(r'점프[수슈]트|오버[롤올]|(?<![a-z])(?:jumpsuit|overall|dungarees|dress(?![- ]*(?:shirt|pants?|trousers)))(?![a-z])', re.I)
PACK = re.compile(r'(?<!\d)[2-9]\d?\s*[- ]?\s*(?:팩|packs?|pcs)(?![a-z])|(?<!\d)[1-9]\s*\+\s*[1-9](?!\d)|다팩|멀티팩', re.I)
SET = re.compile(r'세트|셋업|투피스|(?<![a-z])(?:set(?:[- ]?up)?|packs?)(?![a-z])', re.I)
SET_MARKER = re.compile(r'\[\s*set\s*\]|\bset\b|세트|투피스', re.I)
DUAL = re.compile(r'(?:후드|집업|맨투맨|셔츠|자켓|재킷|jacket|hood|shirt).{0,55}(?:팬츠|스커트|바지|pants?|skirt|슬리브리스|나시)|(?:팬츠|바지).{0,35}[+&].{0,20}(?:스커트)|(?:가디건).{0,30}(?:나시|탑)|(?:니트|knit)\s*[+&].{0,30}(?:팬츠|바지|pants?)', re.I)
UNDERWEAR_EDGE = re.compile(r'브라캡|브라탑|브라일체|트[렁랭]크|란제리|베이스\s*레이어|(?<![a-z])(?:trunks?|bra|base\s*layer|lingerie)(?![a-z])', re.I)
SPECIAL_EDGE = re.compile(r'스윔|보드\s*쇼츠|워터\s*레깅스|수면|파자마|잠옷|(?<![가-힣])스키|스노우보드|(?<![a-z])(?:swim|pajama|pyjama)(?![a-z])', re.I)
EXACT_OUT_OF_SLOT = frozenset(('원피스', '점프수트', '점프슈트', '오버롤'))
LEGGINGS = re.compile(r'레깅스|(?<![a-z])leggings?(?![a-z])', re.I)
LOWER_TIGHTS = re.compile(r'레깅스|타이즈|타이츠|(?<![a-z])(?:leggings?|tights)(?![a-z])', re.I)
LOWER_TIGHTS_CATEGORY = re.compile(r'^(?:레깅스|타이즈|타이츠|leggings?|tights)(?:\s*[/·&]\s*(?:레깅스|타이즈|타이츠|leggings?|tights))*$', re.I)
OTHER_GARMENT_MENTION = re.compile(r'(?:레깅스|타이즈|타이츠)(?:와|과|랑|에)\s*(?:입|매치|코디|함께)|(?:레깅스|타이즈|타이츠)\s*(?:코디용|와\s*함께)', re.I)
UPPER_SALE_NAME = re.compile(r'티셔츠|맨투맨|후디|후드|스웨트셔츠|바람막이|(?:t[- ]?shirt|hoodie|sweatshirt)', re.I)


def lower_tights_match(item, name, category):
    """A sold lower garment, not a word referring to clothes worn with it."""
    direct = LOWER_TIGHTS_CATEGORY.fullmatch(category.strip())
    if direct:
        return direct
    if item.get('slot') != 'bottom' or OTHER_GARMENT_MENTION.search(name) or UPPER_SALE_NAME.search(name):
        return None
    return LOWER_TIGHTS.search(name)


def classify(item, policy_version=POLICY_VERSION):
    """Inspect every item using only bound catalog fields. No brand/color scoring."""
    if policy_version == EXERCISE_POLICY_VERSION:
        from common.catalog_exercise import classify as classify_exercise
        return classify_exercise(item, classify(item, STAGE_POLICY_VERSION))
    if policy_version == STAGE_POLICY_VERSION:
        from common.catalog_stages import classify as classify_stages
        return classify_stages(item, classify, POLICY_VERSION)
    name = str(item.get('name') or '')
    category = str(item.get('sub_category_raw') or '')
    if policy_version not in SUPPORTED_POLICIES:
        raise ValueError('unsupported_eligibility_policy')
    lower = (LEGGINGS.search(category) or LEGGINGS.search(name)) if policy_version == LEGACY_POLICY_VERSION else lower_tights_match(item, name, category)
    text = name + ' ' + category
    state, reason, match = 'eligible', 'single_garment', None
    if item.get('curation_status') not in SERVICE_STATUSES or not item.get('has_image'):
        state, reason = 'excluded', 'source_rejected'
    elif BRA_CATEGORY.fullmatch(category) or BRA.search(name):
        state, reason, match = 'excluded', 'bra_underwear', BRA_CATEGORY.fullmatch(category) or BRA.search(name)
    elif UNDERWEAR.search(text):
        state, reason, match = 'excluded', 'underwear', UNDERWEAR.search(text)
    elif lower:
        state, reason, match = 'excluded', 'leggings', lower
    elif SWIM.search(text):
        state, reason, match = 'excluded', 'swimwear', SWIM.search(text)
    elif category in EXACT_OUT_OF_SLOT or BODY.search(text):
        state, reason, match = 'excluded', 'whole_body', BODY.search(text)
    elif PACK.search(name) and not re.search(r'단품\s*/|단품\s*또는', name):
        state, reason, match = 'excluded', 'multipack', PACK.search(name)
    elif SET_MARKER.search(name) and DUAL.search(name):
        state, reason, match = 'excluded', 'multi_garment_set', DUAL.search(name)
    elif SET.search(name) or PACK.search(name) or (item.get('is_bundle') and not re.search(r'(?i)[a-z]set[a-z]*|set[a-z]+', name)):
        state, reason, match = 'review', 'sale_unit_uncertain', SET.search(name) or PACK.search(name)
    elif UNDERWEAR_EDGE.search(text):
        state, reason, match = 'review', 'underwear_or_outerwear', UNDERWEAR_EDGE.search(text)
    elif SPECIAL_EDGE.search(text):
        state, reason, match = 'review', 'special_use_uncertain', SPECIAL_EDGE.search(text)
    elif item.get('slot') not in SLOTS:
        state, reason = 'review', 'slot_uncertain'
    elif {'category_mismatch', 'l2_unmapped'} & set(item.get('curation_reasons', [])):
        state, reason = 'review', 'legacy_curation_uncertain'
    elif item.get('is_bundle'):
        reason = 'bundle_substring_false_positive'
    return {'status': state, 'reason': reason, 'message': REASONS[reason],
            'matched_text': match.group(0) if match else None,
            'image_observation': 'not_inferred_from_text', 'policy_version': policy_version}


def blocked(catalog, key, stage=None):
    """Removal metadata for old tabs and saved snapshots, never a replacement item."""
    removal = getattr(catalog, 'eligibility_blocked', {}).get(key)
    if removal or stage is None:
        return removal
    item = getattr(catalog, 'items', {}).get(key, {})
    from common.catalog_stages import allowed
    if not allowed(item, stage):
        return {'item_id': key, **item['service_eligibility'], 'stage': stage}
    return None


def cached_ids(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ('item_id', 'product_id', 'anchor_item_id', 'replacement_item_id') and isinstance(item, str):
                yield item
            elif key in ('current_item_ids', 'item_ids') and isinstance(item, list):
                yield from (v for v in item if isinstance(v, str))
            elif isinstance(item, (dict, list)):
                yield from cached_ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from cached_ids(item)
