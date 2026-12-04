"""Capture the running V1 without restart/AI/Redis mutation. No git checkout/reset."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from v1_recovery_common import digest, run, private_write, restrict_directory, write_json

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("frontend", "api-gateway", "search-engine", "rec-models", "dashboard", "ct-pipeline", "simulator", "redis", "minio")
SOURCE_DIRS = ("api_gateway", "common", "search_engine", "rec_models", "dashboard", "ct_pipeline",
               "simulator", "data_pipeline", "persona", "frontend", "tools", "tests", "docs", "infra")
EXCLUDED = {"node_modules", "dist", "__pycache__", ".git", ".env", ".venv"}
RUNTIME_EXPORT = """
import io,tarfile,pathlib,sys
root=pathlib.Path('/app'); stream=io.BytesIO()
allowed={'common','search_engine','rec_models','api_gateway','persona','dashboard','ct_pipeline','simulator','evaluation'}
with tarfile.open(fileobj=stream,mode='w') as tar:
 for p in sorted(root.rglob('*')):
  rel=p.relative_to(root)
  if not p.is_file() or p.is_symlink() or '__pycache__' in rel.parts or '.env' in rel.parts or 'reports' in rel.parts:continue
  if rel.parts[0] in allowed or (len(rel.parts)==1 and p.name.startswith('requirements') and p.suffix=='.txt'):
   tar.add(p,arcname=rel.as_posix(),recursive=False)
sys.stdout.buffer.write(stream.getvalue())
"""


def host_sources(out):
    files = []
    for directory in SOURCE_DIRS:
        files.extend(p for p in (ROOT / directory).rglob("*") if p.is_file()
                     and not any(part in EXCLUDED for part in p.relative_to(ROOT).parts))
    files.extend(p for p in ROOT.iterdir() if p.is_file() and
                 (p.suffix in (".md", ".yml", ".txt") or p.name in (".dockerignore", ".gitignore", ".env.example")))
    files.extend(p for p in (ROOT / "evaluation").iterdir() if p.is_file() and p.suffix in (".py", ".jsonl"))
    with tarfile.open(out / "workspace-mixed-evidence.tar", "x") as tar:
        for p in sorted(set(files)):
            tar.add(p, arcname=p.relative_to(ROOT).as_posix(), recursive=False)
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(set(files))}


def runtime_sources(out, containers):
    result = {}
    for role, container in containers.items():
        if role in ("redis", "minio", "frontend"):
            continue
        raw = run(["docker", "exec", container["Id"], "python", "-c", RUNTIME_EXPORT])
        (out / (role + "-runtime-source.tar")).write_bytes(raw)
        matches, different, missing = [], [], []
        entries = {}
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            for member in tar:
                data = tar.extractfile(member).read()
                sha = hashlib.sha256(data).hexdigest()
                entries[member.name] = sha
                host = ROOT / member.name
                if not host.is_file(): missing.append(member.name)
                elif digest(host) != sha: different.append(member.name)
                else: matches.append(member.name)
        packages = run(["docker", "exec", container["Id"], "python", "-m", "pip", "list", "--format=json", "--disable-pip-version-check"])
        (out / (role + "-installed-packages.json")).write_bytes(packages)
        result[role] = {"files": entries, "host_matches": matches, "host_differs": different, "host_missing": missing}
    return result


def frozen_config(containers, project, snapshot):
    config = {"name": project, "services": {}, "volumes": {}, "networks": {}}
    public_mounts = {}
    for role, c in containers.items():
        service = {"image": c["Image"], "pull_policy": "never", "environment": c["Config"]["Env"],
            "command": c["Config"]["Cmd"], "restart": c["HostConfig"]["RestartPolicy"]["Name"],
            "read_only": c["HostConfig"]["ReadonlyRootfs"], "working_dir": c["Config"].get("WorkingDir", "")}
        if c["Config"].get("Entrypoint"): service["entrypoint"] = c["Config"]["Entrypoint"]
        if c["Config"].get("User"): service["user"] = c["Config"]["User"]
        health = c["Config"].get("Healthcheck")
        if health:
            service["healthcheck"] = {"test": health["Test"]}
            for source, target in (("Interval", "interval"), ("Timeout", "timeout"), ("StartPeriod", "start_period")):
                if source in health: service["healthcheck"][target] = str(health[source]) + "ns"
            if "Retries" in health: service["healthcheck"]["retries"] = health["Retries"]
        if c["HostConfig"].get("Tmpfs"): service["tmpfs"] = [k + (":"+v if v else "") for k,v in c["HostConfig"]["Tmpfs"].items()]
        service["ports"] = [{"target": int(port.split('/')[0]), "published": entry["HostPort"],
            "host_ip": entry["HostIp"], "protocol": port.split('/')[1]} for port, entries in
            (c["HostConfig"].get("PortBindings") or {}).items() for entry in (entries or [])]
        mounts = []
        for mount in c["Mounts"]:
            if mount["Type"] == "tmpfs": continue
            entry = {"type": mount["Type"], "target": mount["Destination"], "read_only": not mount["RW"]}
            if mount["Type"] == "volume":
                logical = role + "_data"
                config["volumes"][logical] = {"external": True, "name": mount["Name"]}
                entry["source"] = logical
            else:
                dest = mount["Destination"]
                if dest.endswith("/.env"): source = "__RESTORE_ROOT__/.env"
                elif dest.endswith("/data/index"): source = str(snapshot / "catalog/index")
                elif dest.endswith("/data/processed"): source = str(snapshot / "catalog/processed")
                else: source = mount["Source"]
                entry["source"] = source
            mounts.append(entry)
        service["volumes"] = mounts
        networks = list(c["NetworkSettings"]["Networks"])
        service["networks"] = networks
        for network in networks: config["networks"][network] = {"external": True, "name": network}
        config["services"][role] = service
        public_mounts[role] = mounts
    # Preserve the already-approved dependency order, not pipeline/build definitions.
    resolved = json.loads(run(["docker", "compose", "config", "--format", "json"]))
    for role in containers:
        dependencies = resolved["services"][role].get("depends_on")
        if dependencies: config["services"][role]["depends_on"] = dependencies
    return config, public_mounts, resolved


def capture(destination, expected_catalog='v20261116-0441'):
    destination = destination.resolve()

    version = (ROOT / 'data/index/current').read_text().strip()
    if version != expected_catalog:
        raise ValueError('unexpected catalog; explicit expected version required')
    if destination.exists(): raise FileExistsError("never overwrite a recovery checkpoint")
    if not destination.is_relative_to(ROOT / "data/recovery"):
        raise ValueError("capture must be inside ignored data/recovery")
    destination.mkdir(parents=True)
    restrict_directory(destination)
    names = ["pickwear-" + role + "-1" for role in ROLES]
    records = json.loads(run(["docker", "inspect", *names]))
    containers = {c["Config"]["Labels"]["com.docker.compose.service"]: c for c in records}
    projects = {c["Config"]["Labels"]["com.docker.compose.project"] for c in records}
    if projects != {"pickwear"} or set(containers) != set(ROLES): raise ValueError("deployment identity mismatch")
    env_bytes = (ROOT / ".env").read_bytes()
    private_write(destination / ".env.dpapi", env_bytes)
    private_write(destination / "containers.inspect.dpapi", json.dumps(records).encode())
    workspace = host_sources(destination)
    runtime = runtime_sources(destination, containers)
    frontend_dir = destination / "frontend-running"
    run(["docker", "cp", containers["frontend"]["Id"] + ":/usr/share/nginx/html", str(frontend_dir)])
    frontend_hashes = {p.relative_to(frontend_dir).as_posix(): digest(p) for p in frontend_dir.rglob("*") if p.is_file()}
    dist_matches = all((ROOT / "frontend/dist" / name).is_file() and digest(ROOT / "frontend/dist" / name) == sha
                       for name, sha in frontend_hashes.items())
    current = (ROOT / "data/index/current").read_bytes()
    version = current.decode().strip()
    if version != expected_catalog: raise ValueError("catalog changed during capture")
    index = destination / "catalog/index"
    index.mkdir(parents=True)
    shutil.copytree(ROOT / "data/index" / version, index / version)
    (index / "current").write_bytes(current)
    shutil.copytree(ROOT / "data/processed", destination / "catalog/processed")
    shutil.copyfile(ROOT / "persona/persona_registry.json", destination / "operating-registry.json")
    for name in ("docker-compose.yml", "docker-compose.prod.yml"):
        shutil.copyfile(ROOT / name, destination / name)
    config, mounts, resolved = frozen_config(containers, "pickwear", destination)
    private_write(destination / "compose.frozen.dpapi", json.dumps(config).encode())
    private_write(destination / "compose.resolved.dpapi", json.dumps(resolved).encode())
    image_ids = list(dict.fromkeys(c["Image"] for c in records))
    image_records = json.loads(run(["docker", "image", "inspect", *image_ids]))
    private_write(destination / "images.inspect.dpapi", json.dumps(image_records).encode())
    required_space = sum(i["Size"] for i in image_records)
    if shutil.disk_usage(destination).free < required_space * 2: raise ValueError("insufficient free space for image archive")
    run(["docker", "image", "save", "--output", str(destination / "v1-images.tar"), *image_ids])
    private_write(destination / "workspace-git-status.dpapi", run(["git", "status", "--porcelain=v1", "--untracked-files=all"]))
    manifest = {"schema_version": 1, "baseline": destination.name, "captured_at": datetime.now(timezone.utc).isoformat(),
        "scope": "running role images/sources and current workspace evidence; differences recorded, not reproducible-build proof",
        "project": "pickwear", "git_commit": run(['git','rev-parse','HEAD']).decode().strip(), "catalog_version": version,
        "current_sha256": hashlib.sha256(current).hexdigest(), "registry_sha256": digest(ROOT / "persona/persona_registry.json"),
        "env_sha256": hashlib.sha256(env_bytes).hexdigest(), "private_encryption": "DPAPI CurrentUser; original Windows login required",
        "services": {role: {"container_id": c["Id"], "image_id": c["Image"], "started_at": c["State"]["StartedAt"],
                    "restart_count": c["RestartCount"], "mounts": mounts[role]} for role,c in containers.items()},
        "image_sizes": {i["Id"]: i["Size"] for i in image_records}, "workspace_source_hashes": workspace,
        "runtime_source_comparison": runtime, "frontend_running_hashes": frontend_hashes,
        "host_dist_matches_running": dist_matches, "restore_executed": False,
        "redis_state_snapshot": False, "minio_objects_copied": False,
        "files": {p.relative_to(destination).as_posix(): {"sha256": digest(p), "bytes": p.stat().st_size}
                  for p in sorted(destination.rglob("*")) if p.is_file()}}
    write_json(destination / "recovery_manifest.json", manifest)
    if (ROOT / ".env").read_bytes() != env_bytes or (ROOT / "data/index/current").read_bytes() != current:
        raise ValueError("input changed during capture; do not certify checkpoint")
    print(json.dumps({"snapshot": str(destination), "services": len(containers), "host_dist_matches_running": dist_matches,
        "runtime_differences": {r: len(v["host_differs"]) for r,v in runtime.items()}, "restore_executed": False}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument('--expected-catalog', default='v20261116-0441')
    args = parser.parse_args()
    capture(args.destination, args.expected_catalog)
