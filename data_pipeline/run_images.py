"""Run S1-S3 only. No catalog publication, vector reads, or AI calls."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import time
import traceback
import uuid

from common.object_store import ObjectStore, StoreUnavailable, settings
from data_pipeline.s1_extract import extract
from data_pipeline.s2_store_images import (Downloader, ImageFetchError, StopRequested,
                                          store_image, RETRY_DELAYS_SECONDS)
from data_pipeline.s3_validate_images import InvalidImage, validate_and_store
from data_pipeline.state import load_assets, pending, write_assets, write_json, writer_lock

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_EVERY = 25
MINIMUM_LIMIT = 1


def already_ok(asset, store):
    if asset.get("status") != "ok":
        return False
    original = store.head(asset["object_key"])
    thumb = store.head(asset["thumb_key"])
    return bool(original and thumb
                and original["ContentLength"] == asset["bytes"]
                and original.get("Metadata", {}).get("sha256") == asset["sha256"]
                and thumb.get("Metadata", {}).get("original_sha256") == asset["sha256"])


def process_product(product, old, store, downloader, from_dir=None):
    if (not from_dir and old.get("source_url") == product["image_url"]
            and old.get("status") == "not_found" and old.get("failure_reason") == "not_found"
            and old.get("attempts", 0) >= len(RETRY_DELAYS_SECONDS) + 1):
        return {**old, "last_action": "skipped_final_failure"}, {"S2": 0, "S3": 0}
    if already_ok(old, store):
        return {**old, "last_action": "skipped", "attempts": 0}, {"S2": 0, "S3": 0}
    asset = pending(product)
    timings = {"S2": 0, "S3": 0}
    start = time.monotonic()
    try:
        body, acquired = store_image(product, store, downloader, from_dir)
        asset.update(acquired)
    except ImageFetchError as error:
        asset.update(status="not_found" if error.reason in ("not_found", "local_image_missing") else "pending",
                     failure_reason=error.reason, attempts=error.attempts, last_action="failed")
        return asset, {"S2": time.monotonic() - start, "S3": 0}
    timings["S2"] = time.monotonic() - start
    start = time.monotonic()
    try:
        asset = validate_and_store(body, asset, store)
        asset["last_action"] = "recovered" if asset["reused_original"] else "success"
    except InvalidImage as error:
        asset.update(status="invalid", failure_reason=str(error), last_action="failed")
    timings["S3"] = time.monotonic() - start
    return asset, timings


def run(args):
    config = settings()
    data = Path(config.get("DATA_DIR") or ROOT / "data").resolve()
    processed = data / "processed"
    stop_file = processed / "m1a.stop"
    with writer_lock(processed / "m1a.lock"):
        return run_locked(args, data, processed, stop_file)


def run_locked(args, data, processed, stop_file):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    run_dir = data / "runs" / run_id
    run_dir.mkdir(parents=True)
    log_path = run_dir / "progress.jsonl"
    stopped = False

    def request_stop(*_):
        nonlocal stopped
        stopped = True

    def should_stop():
        return stopped or stop_file.exists()

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)

    def log(event):
        event = {"time": datetime.now(timezone.utc).isoformat(), "run_id": run_id, **event}
        line = json.dumps(event, ensure_ascii=False)
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        print(line, flush=True)

    start = time.monotonic()
    products, raw = extract(data / "raw/catalog_candidate.sqlite")
    s1_seconds = time.monotonic() - start
    selected = products
    if getattr(args, "start_id", None):
        if args.start_id not in {p["id"] for p in products}:
            raise RuntimeError("start_id_not_in_catalog")
        selected = [p for p in products if p["id"] >= args.start_id]
    selected = selected[:args.limit] if args.limit else selected
    assets = load_assets(processed, products)
    store = ObjectStore()
    downloader = Downloader(stop=should_stop, log=log)
    processed_ids = []
    actions = Counter()
    seconds = Counter(S2=0.0, S3=0.0)
    manifest = {"run_id": run_id, "catalog_version": None, "published": False,
                "state": "running", "pid": os.getpid(), "catalog_rows": len(products),
                "supervisor_pid": int(os.environ.get("COLLECTION_SUPERVISOR_PID", "0")),
                "selected_count": len(selected), "raw_payload_rows": len(raw),
                "selection": "id ascending (string)", "from_dir": str(args.from_dir) if args.from_dir else None,
                "started_at": datetime.now(timezone.utc).isoformat(), "stages": []}
    del raw

    def checkpoint():
        completed = [assets[item_id] for item_id in processed_ids]
        s2_out = sum(bool(asset.get("object_key")) for asset in completed)
        ok = sum(asset["status"] == "ok" for asset in completed)
        failures = [{"item_id": asset["item_id"], "reason": asset["failure_reason"],
                     "status": asset["status"], "attempts": asset["attempts"]}
                    for asset in completed if asset.get("failure_reason")]
        manifest.update(
            updated_at=datetime.now(timezone.utc).isoformat(), processed_count=len(completed),
            unprocessed_selected=len(selected) - len(completed), actions=dict(actions),
            status_counts=dict(Counter(asset["status"] for asset in assets.values())),
            image_requests=downloader.requests, http_retries=downloader.retries, failures=failures,
            success_rate=ok / len(completed) if completed else None,
            stages=[
                {"stage": "S1", "name": "extract", "in": len(selected), "out": len(selected),
                 "catalog_read": len(products), "not_selected": len(products) - len(selected),
                 "dropped": 0, "seconds": s1_seconds},
                {"stage": "S2", "name": "store_images", "in": len(selected), "out": s2_out,
                 "dropped": len(completed) - s2_out, "seconds": seconds["S2"],
                 "pending": len(selected) - len(completed),
                 "skipped_existing": actions["skipped"] + actions["recovered"],
                 "reasons": dict(Counter(f["reason"] for f in failures if f["status"] != "invalid"))},
                {"stage": "S3", "name": "validate_images", "in": s2_out, "out": ok,
                 "dropped": s2_out - ok, "seconds": seconds["S3"],
                 "reasons": dict(Counter(f["reason"] for f in failures if f["status"] == "invalid"))}],
            selection_counts={"catalog": len(products), "selected": len(selected),
                              "processed": len(completed), "not_selected": len(products) - len(selected)})
        write_assets(processed / "assets.parquet", assets)
        write_json(run_dir / "manifest.json", manifest)
        write_json(processed / "m1a_progress.json", {**manifest, "log_path": str(log_path),
                                                   "manifest_path": str(run_dir / "manifest.json")})
        try:
            store.put(f"runs/{run_id}/manifest.json", json.dumps(manifest).encode(), "application/json")
        except StoreUnavailable:
            log({"event": "manifest_upload_deferred", "local_manifest_saved": True})

    log({"event": "started", "pid": os.getpid(), "catalog_rows": len(products),
         "selected": len(selected)})
    checkpoint()
    active_item = None
    try:
        store.ensure_bucket()
        for product in selected:
            active_item = product["id"]
            if should_stop():
                raise StopRequested()
            asset, timings = process_product(product, assets[product["id"]], store, downloader, args.from_dir)
            assets[product["id"]] = asset
            write_json(processed / "m1a_assets" / (product["id"] + ".json"), asset)
            processed_ids.append(product["id"])
            actions[asset["last_action"]] += 1
            seconds.update(timings)
            log({"event": "item", "item_id": product["id"], "status": asset["status"],
                 "action": asset["last_action"], "reason": asset.get("failure_reason"),
                 "processed": len(processed_ids), "selected": len(selected)})
            if len(processed_ids) % CHECKPOINT_EVERY == 0:
                checkpoint()
        manifest["state"] = ("incomplete" if any(assets[p["id"]]["status"] == "pending"
                                                 for p in selected) else "completed")
    except StopRequested:
        manifest["state"] = "stopped"
    except StoreUnavailable:
        manifest["state"] = "blocked_object_store"
        manifest["termination"] = {"reason": "object_store_unavailable", "item_id": active_item}
        log({"event": "paused", "reason": "object_store_unavailable", "resume_safe": True})
    except Exception as error:
        manifest["state"] = "failed"
        # Frame locations only: exception text/locals may contain credentials or signed URLs.
        details = {"error_type": type(error).__name__, "item_id": active_item,
                   "frames": [{"file": f.filename, "line": f.lineno, "function": f.name}
                              for f in traceback.extract_tb(error.__traceback__)]}
        manifest["termination"] = details
        log({"event": "failed", **details, "resume_safe": True})
    finally:
        checkpoint()
    log({"event": manifest["state"], "processed": len(processed_ids), "actions": dict(actions),
         "image_requests": downloader.requests, "manifest_path": str(run_dir / "manifest.json")})
    return 0 if manifest["state"] in ("completed", "stopped") else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--from-dir", type=Path)
    parser.add_argument("--start-id", help="Inclusive string ID boundary; applied before --limit")
    args = parser.parse_args()
    if args.limit is not None and args.limit < MINIMUM_LIMIT:
        parser.error("--limit must be positive")
    if args.from_dir and not args.from_dir.is_dir():
        parser.error("--from-dir must exist")
    try:
        return run(args)
    except (StoreUnavailable, RuntimeError) as error:
        print(json.dumps({"event": "startup_failed", "reason": str(error)}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
