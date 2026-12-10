"""Isolated-only delta admission over the exact published base, never a live release."""
import os
from common.style_artifact import REVIEW_SCOPE, RELEASE_SCOPE


def overlay(store, calculate):
    path=os.environ.get('STYLE_LABEL_DELTA_PATH')
    if not path:return
    if os.environ.get('STYLE_RUNTIME')!='isolated' or store.scope not in (RELEASE_SCOPE,'catalog_rebase_candidate'):
        raise ValueError('style_delta_isolated_published_base_required')
    # Load uses exact environment identity. Avoid changing process-wide variables:
    # a separate checker accepts explicit expected identities instead.
    from common.style_artifact import read_delta
    labels,metadata=read_delta(path,store.catalog,store.definition,calculate,
        os.environ.get('STYLE_LABEL_DELTA_SHA256'),os.environ.get('STYLE_LABEL_DELTA_VERSION'),
        store.artifact['artifact_sha256'])
    if set(labels)&set(store.labels):raise ValueError('style_delta_cannot_replace_published_items')
    if set(metadata.get('held_item_ids',[]))&set(store.labels):raise ValueError('style_delta_cannot_hold_published_items')
    store.labels={**store.labels,**labels}
    metadata['base_release_sha256']=store.artifact['artifact_sha256']
    metadata['held_item_ids']=sorted((set(metadata.get('held_item_ids',[]))|set(store.artifact.get('held_item_ids',[])))-set(labels))
    store.artifact=metadata;store.scope=REVIEW_SCOPE
    store.label_version=metadata['label_version']+'+base-'+metadata['base_release_sha256'][:12]
