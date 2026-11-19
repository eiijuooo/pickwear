"""Detached collector supervisor: record abnormal worker exit without editing assets."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

from common.object_store import settings
from data_pipeline.state import write_json, writer_lock

ROOT = Path(__file__).resolve().parents[1]


def record_exit(processed, supervisor_pid, returncode):
    path = processed / "m1a_progress.json"
    if not path.exists():
        return
    with writer_lock(processed / "m1a.lock"):
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("supervisor_pid") != supervisor_pid or state.get("state") != "running":
            return
        state.update(state="failed", updated_at=datetime.now(timezone.utc).isoformat(),
                     termination={"reason": "worker_exited_without_final_checkpoint",
                                  "exit_code": returncode})
        write_json(path, state)
        if state.get("manifest_path"):
            write_json(Path(state["manifest_path"]), state)


def main():
    data = Path(settings().get("DATA_DIR") or ROOT / "data").resolve()
    processed = data / "processed"
    if sys.argv[1:] == ["--reconcile"]:
        path = processed / "m1a_progress.json"
        if path.exists():
            state = json.loads(path.read_text(encoding="utf-8"))
            try:
                record_exit(processed, state.get("supervisor_pid"), None)
            except RuntimeError:
                pass  # The active worker still holds the writer lock.
        return 0
    with writer_lock(processed / "m1a_supervisor.lock"):
        env = {**os.environ, "COLLECTION_SUPERVISOR_PID": str(os.getpid())}
        child = subprocess.Popen([sys.executable, "-X", "utf8", "-u", "-m",
                                  "data_pipeline.run_images", *sys.argv[1:]], env=env)
        code = child.wait()
        record_exit(processed, os.getpid(), code)
        write_json(processed / "m1a_exit.json", {
            "supervisor_pid": os.getpid(), "child_pid": child.pid, "exit_code": code,
            "updated_at": datetime.now(timezone.utc).isoformat()})
        return code


if __name__ == "__main__":
    raise SystemExit(main())
