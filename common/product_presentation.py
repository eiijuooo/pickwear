"""Opt-in, evidence-bound purchase units; never change catalog prices or images."""
import hashlib
import json
import os
from pathlib import Path
from common.style_artifact import digest, unique

DEFAULT_VERSION = 'catalog-presentation-v1'
MIN_MULTIPACK = 2
REQUIRED_HASHES = ('image_sha256', 'source_record_sha256')


def load(catalog):
    catalog.presentation_version = DEFAULT_VERSION
    path = os.environ.get('PRODUCT_PRESENTATION_PATH')
    if not path:
        return
    raw = Path(path).read_bytes()
    file_sha = hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw, object_pairs_hook=unique)
    isolated = os.environ.get('PRODUCT_PRESENTATION_RUNTIME') == 'isolated'
    if doc.get('approved') is not True and not (isolated and doc.get('approved') is False):
        raise ValueError('unapproved_product_presentation')
    if doc.get('approved') and not doc.get('approval_id'):
        raise ValueError('product_presentation_approval_missing')
    if (os.environ.get('PRODUCT_PRESENTATION_SHA256') != file_sha
            or doc.get('catalog_version') != catalog.version
            or doc.get('catalog_manifest_sha256') != digest(catalog.manifest) or not doc.get('version')):
        raise ValueError('product_presentation_identity_mismatch')
    entries = doc.get('entries')
    if not isinstance(entries, dict):
        raise ValueError('product_presentation_entries_missing')
    admitted = {}
    for key, row in entries.items():
        item = catalog.items.get(key)
        count = row.get('purchase_count')
        if (not item or row.get('item_id') != key or row.get('name') != item.get('name')
                or row.get('source_image_url') != item.get('source_image_url')
                or row.get('purchase_price') != item.get('price')
                or row.get('price_checked_at') != item.get('price_checked_at')
                or type(count) is not int or count < MIN_MULTIPACK
                or row.get('image_role') != 'product_information_not_garment'
                or any(not isinstance(row.get(k), str) or len(row[k]) != 64 for k in REQUIRED_HASHES)):
            raise ValueError('product_presentation_item_mismatch')
        admitted[key] = {
            'purchase_unit': {'kind': 'multipack', 'count': count, 'price_scope': 'whole_purchase',
                              'outfit_eligible': False, 'basis': 'verified_source_title_and_sale_price'},
            'image_observation': {'role': row['image_role'], 'garment_visible': False,
                                  'same_option_alternative_verified': False},
            'presentation_version': doc['version'] + '@' + file_sha[:12]}
    exclusions=doc.get('outfit_exclusions',{})
    if not isinstance(exclusions,dict):
        raise ValueError('product_outfit_exclusions_invalid')
    for key,row in exclusions.items():
        item=catalog.items.get(key)
        if (not item or row.get('item_id')!=key or row.get('name')!=item.get('name')
                or row.get('source_image_url')!=item.get('source_image_url')
                or row.get('reason')!='human_review_outfit_unsuitable'
                or not row.get('review_card_id')
                or any(not isinstance(row.get(k),str) or len(row[k])!=64
                       for k in ('image_sha256','human_review_sha256'))):
            raise ValueError('product_outfit_exclusion_identity_mismatch')
        admitted.setdefault(key,{}).update(outfit_eligibility={
            'eligible':False,'reason':'individual_outfit_review','scope':'outfit_and_swap_only'},
            presentation_version=doc['version']+'@'+file_sha[:12])
    for key, extra in admitted.items():
        catalog.items[key].update(extra)
    catalog.presentation_version = doc['version'] + '@' + file_sha[:12]
