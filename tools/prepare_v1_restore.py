"""Prepare private rollback configuration only; never run Docker/load/up or change current."""
import argparse
import json
from pathlib import Path
from v1_recovery_common import dpapi, restrict_directory, verify_snapshot, write_json

ROOT = Path(__file__).resolve().parents[1]


def render_config(config, destination):
    # Captured values are literals, not new Compose interpolation expressions.
    return json.dumps(config, ensure_ascii=False).replace("__RESTORE_ROOT__", Path(destination).as_posix()).replace("$", "$$")


def validate_config(config, manifest):
    if config.get("name") != manifest["project"]:
        raise ValueError("project mismatch")
    if set(config["services"]) != set(manifest["services"]):
        raise ValueError("service set mismatch")
    for role, service in config["services"].items():
        expected = manifest["services"][role].get("recovery_image_id", manifest["services"][role]["image_id"])
        if service.get("build") or service.get("image") != expected:
            raise ValueError("not a pinned runtime image")
        if service.get("pull_policy") != "never":
            raise ValueError("image pulling prohibited")
    if any(not value.get("external") for value in config["volumes"].values()):
        raise ValueError("must reuse explicit existing volumes")


def prepare(snapshot, destination):
    snapshot, destination = Path(snapshot).resolve(), Path(destination).resolve()
    if destination.exists():
        raise FileExistsError("never overwrite a restore directory")
    if not destination.is_relative_to(ROOT / "data/recovery") or destination.is_relative_to(snapshot):
        raise ValueError("use a new sibling directory under data/recovery")
    manifest = verify_snapshot(snapshot)
    config_path = snapshot / ("compose.recovery.dpapi" if (snapshot / "compose.recovery.dpapi").exists() else "compose.frozen.dpapi")
    private = dpapi(config_path.read_bytes(), decrypt=True)
    config = json.loads(private)
    validate_config(config, manifest)
    env = dpapi((snapshot / ".env.dpapi").read_bytes(), decrypt=True)
    import hashlib
    if hashlib.sha256(env).hexdigest() != manifest["env_sha256"]:
        raise ValueError("private environment mismatch")
    destination.mkdir(parents=True)
    restrict_directory(destination)
    with (destination / ".env").open("xb") as output:
        output.write(env)
    rendered = render_config(config, destination)
    with (destination / "compose.v1.private.json").open("x", encoding="utf-8") as output:
        output.write(rendered)
    write_json(destination / "PREPARED_NOT_EXECUTED.json", {
        "snapshot": str(snapshot), "project": manifest["project"], "restore_executed": False,
        "warning": "Review latest V2 user/cache/AI ledger compatibility before using up. No database reset."})
    return {"directory": str(destination), "restore_executed": False, "private_config_written": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.snapshot, args.destination), ensure_ascii=False))
