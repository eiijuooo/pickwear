"""Validate explicit human decisions separately from artifact publication eligibility."""
from common.style_artifact import digest

REVIEW_VERSION='railway-quality-review-v3'
PRODUCT_DECISIONS={'okay','modify','hold'}
OUTFIT_DECISIONS={'wear','swap','none'}
BINDINGS=('observation_sha256','original_image_sha256','policy_sha256','label_candidate_sha256','review_fingerprint')


def validate(review, data, final=True):
    if (review.get('source')!='human_explicit_choices' or not str(review.get('reviewer','')).strip()
            or review.get('review_version')!=REVIEW_VERSION or review.get('data_sha256')!=digest(data)):
        raise ValueError('review_identity_or_version_mismatch')
    if final and review.get('submission_kind')!='final':raise ValueError('draft_is_not_final_submission')
    cards={c['card_id']:c for c in data['cards']};decisions=review.get('decisions',[])
    if not decisions:raise ValueError('zero_decisions_not_submitted')
    ids=[r.get('card_id') for r in decisions]
    if len(ids)!=len(set(ids)) or set(ids)-set(cards):raise ValueError('review_card_ids_invalid')
    if final and set(ids)!=set(cards):raise ValueError('unselected_cards_remain')
    for row in decisions:
        card=cards[row['card_id']]
        if row.get('item_id')!=card.get('item_id') or any(row.get(k)!=card.get(k) for k in BINDINGS):
            raise ValueError('review_evidence_changed')
        allowed=PRODUCT_DECISIONS if card['kind']=='product' else OUTFIT_DECISIONS
        if row.get('decision') not in allowed:raise ValueError('review_decision_invalid')
    return {'reviewed_products':sum(cards[k]['kind']=='product' for k in ids),
        'reviewed_outfits':sum(cards[k]['kind']=='outfit' for k in ids),
        'automatic_held_ids':[cards[k]['item_id'] for k in ids if cards[k].get('held')],
        'publication_approved':False}
