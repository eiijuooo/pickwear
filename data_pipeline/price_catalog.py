"""Build immutable price-only derivatives, then CAS activation and rollback."""
from contextlib import ExitStack
from datetime import datetime, timezone
import copy
from pathlib import Path
import shutil
import numpy as np
import pyarrow.parquet as pq
from common.catalog_policy import POLICY_VERSION
from data_pipeline.catalog_io import write_table
from data_pipeline import price_admission
from data_pipeline.derive_no_newness import representatives, REUSED
from data_pipeline.persona_scores import score_items, load_registry
from data_pipeline.price_contract import digest, load, make_plan, PRICE_FIELDS, price_values
from data_pipeline.s8_publish import VERSION_PATTERN, PROCESSED_FILES, publish
from data_pipeline.state import atomic_write, write_json, writer_lock

SANDBOX_MARKER = '.price-validation-sandbox'
ROOT = Path(__file__).resolve().parents[1]


def folder(data, version):
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError('invalid_version')
    p = data / 'index' / version
    if p.resolve().parent != (data / 'index').resolve():
        raise ValueError('version_outside_index')
    return p


def test_guard(data, plan):
    if plan.get('test_only') and (not (data / SANDBOX_MARKER).is_file() or data.resolve() == (ROOT / 'data').resolve()):
        raise ValueError('test_input_requires_isolated_sandbox')


def verify_base(base, plan):
    if (digest(base / 'manifest.json') != plan['base_manifest_sha256'] or
            digest(base / 'items.parquet') != plan['base_items_sha256']):
        raise ValueError('base_changed_since_plan')


def build(data, version, plan_path, input_path):
    data, plan_path = Path(data), Path(plan_path)
    plan = load(plan_path); test_guard(data, plan)
    base = folder(data, plan['base_version']); verify_base(base, plan)
    output = folder(data, version)
    if output.exists() or version == base.name:
        raise ValueError('version_exists')
    if not plan['changed_count']:
        raise ValueError('no_verified_changes')
    manifest = copy.deepcopy(load(base / 'manifest.json'))
    registry = load_registry(base / 'persona_registry.json')
    if registry.get('policy_version') != POLICY_VERSION:
        raise ValueError('registry_policy')
    items = pq.read_table(base / 'items.parquet').to_pylist()
    if make_plan(base, input_path, items) != plan:
        raise ValueError('observations_changed_since_review')
    old = copy.deepcopy(items); by = {r['item_id']: r for r in items}
    for change in plan['changes']:
        if price_values(by[change['item_id']]) != change['before']:
            raise ValueError('before_price_mismatch')
        by[change['item_id']].update(change['after'])
    admission = price_admission.prepare(base, manifest, old, items, version)
    # Full recalc: changing one price can alter its category's percentile boundary.
    scores, persona = score_items(items, registry)
    keys = [p['key'] for p in registry['personas']]
    ids = load(base / 'item_ids.json'); matrix = np.load(base / 'item_embeddings.npy', allow_pickle=False)
    selected, centroids = representatives(scores, ids, matrix, keys)
    output.mkdir(parents=True)
    for name in REUSED:
        shutil.copy2(base / name, output / name)
    shutil.copy2(base / 'persona_registry.json', output / 'persona_registry.json')
    write_table(output / 'items.parquet', items); write_table(output / 'item_persona_scores.parquet', scores)
    np.save(output / 'persona_centroids.npy', centroids, allow_pickle=False)
    write_json(output / 'persona_representatives.json', {'keys': keys, 'items': selected})
    shutil.copy2(plan_path, output / 'price_changes.json')
    checks = {
        'non_price_fields_preserved': all({k:v for k,v in a.items() if k not in PRICE_FIELDS} ==
            {k:v for k,v in b.items() if k not in PRICE_FIELDS} for a,b in zip(old,items)),
        'reused_bytes': all(digest(base / n) == digest(output / n) for n in REUSED),
        'score_distribution': all(np.isfinite([r[k] for k in keys]).all() and
            min(r[k] for k in keys) > 0 and np.isclose(sum(r[k] for k in keys),1) for r in scores),
        'centroids_finite': bool(np.isfinite(centroids).all()),
        'failed_observations_preserved': all(price_values(by[r['item_id']]) == r['retained'] for r in plan['failures']),
    }
    if not all(checks.values()):
        raise ValueError('price_candidate_validation_failed')
    manifest.update(catalog_version=version, run_id='price-'+version, previous_current=base.name,
                    published=False, persona=persona, started_at=datetime.now(timezone.utc).isoformat())
    if 'derivation' in manifest:
        manifest['base_derivation']=manifest.pop('derivation')
    manifest['price_update'] = {'plan_sha256': digest(plan_path), 'base_version':base.name,
        'base_manifest_sha256':plan['base_manifest_sha256'], 'test_only':plan['test_only'],
        'input_sha256':plan['input_sha256'], 'changed_count':plan['changed_count'],
        'failed_count':len(plan['failures']), 'price_source':'manual verified evidence',
        'object_checks':'reuse base publication evidence; immutable image/index bytes retained',
        'checks':checks}
    manifest['base_stages'] = manifest.pop('stages', [])
    manifest['stages'] = [{'stage':'manual_price_update','in':len(items),'out':len(items),'changed':plan['changed_count']},
                          {'stage':'recompute_persona','in':len(items),'out':len(scores)}]
    price_admission.write(output, manifest, admission, items)
    manifest['artifact_sha256'] = {p.name:digest(p) for p in output.iterdir() if p.is_file()}
    manifest['artifacts'] = sorted(manifest['artifact_sha256'])
    write_json(output / 'manifest.json', manifest)
    return output


def verify_candidate(data, version, approval):
    output = folder(data, version); manifest = load(output / 'manifest.json')
    plan = load(output / 'price_changes.json'); test_guard(data, plan)
    if manifest['price_update']['plan_sha256'] != approval or digest(output/'price_changes.json') != approval:
        raise ValueError('reviewed_plan_sha_mismatch')
    verify_base(folder(data, plan['base_version']), plan)
    if any(digest(output / n) != h for n,h in manifest['artifact_sha256'].items()):
        raise ValueError('candidate_artifact_changed')
    return output, manifest


def locks(data):
    stack = ExitStack()
    try:
        stack.enter_context(writer_lock(data / 'processed/m1b.lock'))
        stack.enter_context(writer_lock(data / 'processed/m1a.lock'))
        return stack
    except Exception:
        stack.close(); raise


def activate(data, version, approval, expected_current, store):
    data = Path(data)
    with locks(data):
        output, manifest = verify_candidate(data, version, approval)
        current = (data / 'index/current').read_text().strip()
        if current == version and manifest['published']:
            return {'status':'already_active','version':version}
        if current != expected_current or expected_current != manifest['previous_current']:
            raise ValueError('current_changed_since_review')
        publish(data, output, manifest, store)
        return {'status':'activated','version':version,'previous':expected_current,'restart_required':True}


def rollback(data, from_version, store):
    data = Path(data)
    with locks(data):
        changed = load(folder(data, from_version) / 'manifest.json')
        target = folder(data, changed['price_update']['base_version'])
        current = (data / 'index/current').read_text().strip()
        if current == target.name:
            return {'status':'already_rolled_back','version':target.name}
        if current != from_version:
            raise ValueError('current_changed_before_rollback')
        plan = load(folder(data,from_version)/'price_changes.json');verify_base(target,plan)
        receipt = {'from':from_version,'to':target.name,'at':datetime.now(timezone.utc).isoformat()}
        # Metadata failure must leave current and processed untouched.
        import json
        store.put(f"runs/price-{from_version}/rollback.json",json.dumps(receipt).encode(),'application/json')
        processed = data / 'processed'
        saved = {n:(processed/n).read_bytes() if (processed/n).exists() else None for n in PROCESSED_FILES}
        try:
            for n in PROCESSED_FILES:
                body=(target/n).read_bytes();atomic_write(processed/n,lambda f,b=body:f.write(b))
            atomic_write(data/'index/current',lambda f:f.write((target.name+'\n').encode()))
        except Exception:
            for n,b in saved.items():
                if b is None:(processed/n).unlink(missing_ok=True)
                else:atomic_write(processed/n,lambda f,b=b:f.write(b))
            raise
        return {'status':'rolled_back','version':target.name,'restart_required':True}
