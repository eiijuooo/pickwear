"""Check both actual 50-item runs, request timing, and the two object audits."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evaluation/reports"
EXPECTED_SAMPLE = 50
MAX_REQUESTS_PER_SECOND = 2
MIN_REQUEST_SPACING = 0.5


def read(name):
    return json.loads((REPORTS / name).read_text(encoding="utf-8-sig"))


def log(name):
    return [json.loads(line) for line in (REPORTS / name).read_text(encoding="utf-8-sig").splitlines() if line]


def main():
    first, repeat = (read(f"m1a_{name}50_manifest.json") for name in ("first", "repeat"))
    before, after = (read(f"m1a_{name}50_objects.json") for name in ("first", "repeat"))
    first_log, repeat_log = log("m1a_first50.log"), log("m1a_repeat50.log")
    ok_ids = {event["item_id"] for event in first_log
              if event["event"] == "item" and event["status"] == "ok"}
    repeated_requests = {event["item_id"] for event in repeat_log if event["event"] == "image_request"}
    request_times = [[event["monotonic"] for event in events if event["event"] == "image_request"]
                     for events in (first_log, repeat_log)]
    intervals = [later - earlier for times in request_times for earlier, later in zip(times, times[1:])]
    maximum_window = max(sum(start <= value < start + 1 for value in times)
                         for times in request_times for start in times)
    checks = {
        "first_completed_50": first["state"] == "completed" and first["processed_count"] == EXPECTED_SAMPLE,
        "repeat_completed_50": repeat["state"] == "completed" and repeat["processed_count"] == EXPECTED_SAMPLE,
        "first_objects_match": before["passed"], "repeat_objects_match": after["passed"],
        "objects_unchanged": before["objects"] == after["objects"],
        "successful_items_not_requested_again": not (ok_ids & repeated_requests),
        "successful_items_all_skipped": repeat["actions"].get("skipped", 0) == len(ok_ids),
        "requests_at_most_two_per_second": maximum_window <= MAX_REQUESTS_PER_SECOND,
        "request_spacing_at_least_half_second": min(intervals) >= MIN_REQUEST_SPACING,
        "failure_lists_match": first["failures"] == repeat["failures"],
        "catalog_not_published": not first["published"] and not repeat["published"]
                                 and not (ROOT / "data/index/current").exists(),
    }
    result = {"passed": all(checks.values()), "checks": checks,
              "first_success_rate": first["success_rate"], "repeat_actions": repeat["actions"],
              "first_image_requests": first["image_requests"], "repeat_image_requests": repeat["image_requests"],
              "minimum_request_interval_seconds": min(intervals),
              "maximum_requests_in_one_second": maximum_window, "failures": first["failures"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
