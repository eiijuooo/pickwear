"""Independent S4-S8 entry point. Default builds development output only."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import time
import numpy as np

from common.category_l2 import compare_counts
from common.object_store import ObjectStore, StoreUnavailable, settings
from data_pipeline.catalog_io import capture_assets, collection_complete, write_table
from data_pipeline.curation import curate
from data_pipeline.persona_scores import load_registry, score_items
from data_pipeline.s4_normalize import read_source, normalize
from data_pipeline.s6_import_vectors import import_vectors, export_provenance, sha256
from data_pipeline.s7_index import build_index
from data_pipeline.s8_publish import validate_artifacts, publish, VERSION_PATTERN
from data_pipeline.state import atomic_write, write_json, writer_lock

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BUNDLES = 266
SEOUL = timezone(timedelta(hours=9))


def summarize(items):
    return {"rows": len(items), "has_image": sum(item["has_image"] for item in items),
            "has_embedding": sum(item["has_embedding"] for item in items),
            "bundles": sum(item["is_bundle"] for item in items),
            "material_missing": sum(not item["material"] for item in items),
            "curation_status": dict(Counter(item["curation_status"] for item in items)),
            "curation_reasons": dict(Counter(reason for item in items for reason in item["curation_reasons"]))}


def run(args):
    config = settings()
    data = Path(config.get("DATA_DIR") or ROOT / "data").resolve()
    with writer_lock(data / "processed/m1b.lock"):
        # Final publication excludes a concurrent collector without stopping it.
        guard = writer_lock(data / "processed/m1a.lock") if args.publish else nullcontext()
        with guard:
            return build(args, data)


def build(args, data):
    started = time.monotonic()
    version = args.version or datetime.now(SEOUL).strftime("v%Y%m%d-%H%M")
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError("version_must_be_vYYYYMMDD-HHMM")
    output = data / "index" / version
    if output.exists():
        raise ValueError("version_exists_choose_an_unused_minute_version")
    processed = data / "processed"
    assets, asset_bytes, source, snapshot = capture_assets(processed)
    db_path = data / "raw/catalog_candidate.sqlite"
    db_hash = sha256(db_path)
    products, list_prices, provenance = read_source(db_path)
    catalog_ids = {row["id"] for row in products}
    if set(assets) != catalog_ids:
        raise ValueError("assets_catalog_id_mismatch")
    complete = collection_complete(source, assets, catalog_ids)
    if args.publish and not complete:
        raise ValueError("collection_incomplete_final_publication_blocked")
    output.mkdir(parents=True)
    (output / "assets.snapshot.parquet").write_bytes(asset_bytes)
    write_json(output / "collection_source.json", source)
    mode = "final" if args.publish else "development"
    current = data / "index/current"
    previous_current = current.read_text(encoding="utf-8").strip() if current.exists() else None
    previous_count = None
    if previous_current:
        if not VERSION_PATTERN.fullmatch(previous_current):
            raise ValueError("invalid_previous_version")
        previous = json.loads((data / "index" / previous_current / "manifest.json").read_text(encoding="utf-8"))
        previous_count = previous["summary"]["service"]["rows"]
    stages = [{**stage, "execution": "reused_m1a_checkpoint", "source_run_id": source["run_id"],
               "source_state": source["state"], "source_updated_at": source["updated_at"]}
              for stage in source["stages"]]
    manifest = {"run_id": "m1b-" + version, "catalog_version": version, "mode": mode,
                "published": False, "collection_complete": complete, "assets_snapshot": snapshot,
                "source_database": {"path": str(db_path), "sha256": db_hash, "mode": "ro"},
                "previous_current": previous_current, "stages": stages,
                "started_at": datetime.now(SEOUL).isoformat()}

    def stage(number, name, in_count, out_count, start, **extra):
        stages.append({"stage": number, "name": name, "in": in_count, "out": out_count,
                       "dropped": in_count-out_count, "seconds": time.monotonic()-start,
                       "execution": "executed_m1b", **extra})

    clock = time.monotonic()
    items = normalize(products, list_prices, assets)
    registry_path = ROOT / "persona/persona_registry.json"
    registry = load_registry(registry_path)
    persona_scores, persona_report = score_items(items, registry)
    write_table(output / "item_persona_scores.parquet", persona_scores)
    manifest["persona_registry_sha256"] = sha256(registry_path)
    manifest["persona"] = persona_report
    stage("S4", "normalize", len(products), len(items), clock)

    clock = time.monotonic()
    by_id = defaultdict(list)
    for record in provenance:
        by_id[record["product_id"]].append(record)
    items = [curate(item, assets[item["item_id"]], by_id[item["item_id"]], development=not args.publish) for item in items]
    stage("S5", "curate", len(items), len(items), clock,
          status=dict(Counter(item["curation_status"] for item in items)),
          reasons=dict(Counter(reason for item in items for reason in item["curation_reasons"])))

    clock = time.monotonic()
    ids, vectors, vector_report = import_vectors(data / "raw/embeddings", catalog_ids)
    manifest["vectors"] = vector_report
    manifest["embedding_provenance"] = export_provenance(data / "raw/handoff", vector_report)
    valid_ids = set(ids)
    for item in items:
        item["has_embedding"] = item["item_id"] in valid_ids
    validated = output / "validated"
    validated.mkdir()
    np.save(validated / "item_embeddings.npy", vectors, allow_pickle=False)
    write_json(validated / "item_ids.json", ids)
    write_table(output / "items.parquet", items)
    stage("S6", "import_vectors", vector_report["input_rows"], len(ids), clock,
          reasons=dict(Counter(reason for row in vector_report["rejected_rows"] for reason in row["reasons"])))

    clock = time.monotonic()
    index_report = build_index(items, ids, vectors, output)
    manifest["index"] = index_report
    stage("S7", "index", len(ids), index_report["index_size"], clock)
    service = [item for item in items if item["curation_status"] != "rejected"]
    manifest["summary"] = {"source": summarize(items), "service": summarize(service)}
    manifest["category_comparison"] = compare_counts(items)
    manifest["labels"] = {"count": len(manifest["category_comparison"]), "description": "26 groups plus 상의 기타 = 27 labels"}

    clock = time.monotonic()
    store = ObjectStore()
    manifest["consistency"] = validate_artifacts(output, items, assets, store, previous_count)
    checks = manifest["consistency"]["checks"]
    checks["source_unchanged"] = {"status": "PASS" if sha256(db_path) == db_hash else "FAIL"}
    comparisons = manifest["category_comparison"]
    checks["category_tolerance"] = {"status": "PASS" if all(row["within_2_percent"] for row in comparisons) else "FAIL"}
    # SPEC 13.2 exact-match acceptance remains distinct from SPEC 4.3 tolerance.
    checks["category_exact"] = {"status": "PASS" if all(row["exact"] for row in comparisons) else "FAIL"}
    checks["bundle_count"] = {"status": "PASS" if manifest["summary"]["source"]["bundles"] == EXPECTED_BUNDLES else "FAIL"}
    keys = [persona["key"] for persona in registry["personas"]]
    checks["persona_scores"] = {"status": "PASS" if all(np.isclose(sum(row[key] for key in keys), 1)
                                                                    and all(row[key] > 0 for key in keys) for row in persona_scores) else "FAIL"}
    checks["collection_complete"] = {"status": "PASS" if complete else "UNVERIFIED", "source_state": source["state"]}
    expected_hashes = manifest["embedding_provenance"].get("export_hash_match")
    if expected_hashes:
        checks["export_hash_alignment"] = {"status": "PASS" if all(expected_hashes.values()) else "FAIL"}
    manifest["consistency"]["passed"] = all(check["status"] in ("PASS", "N/A") for check in checks.values())
    stage("S8", "validate_publish", index_report["index_size"], index_report["index_size"], clock,
          publication="requested" if args.publish else "withheld_development")
    manifest["elapsed_seconds"] = time.monotonic()-started
    manifest["artifacts"] = sorted(str(path.relative_to(output)) for path in output.rglob("*") if path.is_file())
    write_json(output / "manifest.json", manifest)
    if args.publish:
        publish(data, output, manifest, store)
    else:
        try:
            store.put(f"runs/{manifest['run_id']}/manifest.json", (output / "manifest.json").read_bytes(), "application/json")
        except StoreUnavailable:
            manifest["manifest_upload"] = "deferred_object_store_unavailable"
            write_json(output / "manifest.json", manifest)
        # Never replace an existing published catalog's processed aliases with dev data.
        if not current.exists():
            for name in ("items.parquet", "item_persona_scores.parquet"):
                body = (output / name).read_bytes()
                atomic_write(processed / name, lambda stream, body=body: stream.write(body))
    write_json(processed / "m1b_artifacts.json", {"version": version, "mode": mode,
                                                "published": manifest["published"], "manifest": str(output / "manifest.json")})
    report = ROOT / "evaluation/reports"
    write_json(report / "m1b_result.json", manifest)
    print(json.dumps({"version": version, "mode": mode, "published": manifest["published"],
                      "summary": manifest["summary"], "index": index_report,
                      "consistency": manifest["consistency"]}, ensure_ascii=False, indent=2))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="requires completed image collection and all gates")
    parser.add_argument("--version", help="unused vYYYYMMDD-HHMM, default current Seoul minute")
    args = parser.parse_args()
    try:
        run(args)
    except (ValueError, RuntimeError, StoreUnavailable) as error:
        print(json.dumps({"error": str(error), "published": False}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
