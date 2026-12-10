"""Preserve an existing eligibility audit in a price-only catalog derivative."""
import copy
import json
from types import SimpleNamespace

from common.catalog_admission import ARTIFACT_NAME, load as admission_load, row_hash
from common.style_artifact import unique
from data_pipeline.price_contract import digest
from data_pipeline.state import write_json


def prepare(base, manifest, before, after, version):
    if not manifest.get('eligibility'):
        return None  # Legacy price snapshots remain supported.
    catalog = SimpleNamespace(version=base.name, manifest=manifest,
                              items={row['item_id']: copy.deepcopy(row) for row in before})
    admission_load(catalog, base)  # Reject corrupt or mismatched source evidence.
    doc = json.loads((base / ARTIFACT_NAME).read_bytes(), object_pairs_hook=unique)
    derived = copy.deepcopy(doc)
    derived['catalog_version'] = version
    for row in after:
        derived['eligible'][row['item_id']]['current_row_sha256'] = row_hash(row)
    # Retain the original row/image/label evidence and all blocked decisions.
    return derived


def write(output, manifest, document, items):
    if document is None:
        return
    write_json(output / ARTIFACT_NAME, document)
    manifest['eligibility'] = {
        **manifest['eligibility'], 'sha256': digest(output / ARTIFACT_NAME),
    }
    catalog = SimpleNamespace(version=output.name, manifest=manifest,
                              items={row['item_id']: copy.deepcopy(row) for row in items})
    admission_load(catalog, output)
