"""Read-only archive, DPAPI and Compose checks; no service recovery."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from prepare_v1_restore import validate_config, render_config
from v1_recovery_common import verify_snapshot, dpapi


def archive_image_ids(tar):
    ids = set()
    for entry in json.load(tar.extractfile("manifest.json")):
        ids.add("sha256:" + hashlib.sha256(tar.extractfile(entry["Config"]).read()).hexdigest())
    # Docker Desktop containerd stores image IDs as OCI index/manifest digests,
    # not necessarily the legacy config digest. Verify the referenced bytes.
    if "index.json" in tar.getnames():
        for entry in json.load(tar.extractfile("index.json"))["manifests"]:
            algorithm, digest = entry["digest"].split(":", 1)
            if algorithm != "sha256":
                raise ValueError("unsupported image digest")
            raw = tar.extractfile("blobs/sha256/" + digest).read()
            if len(raw) != entry["size"] or hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("OCI image descriptor mismatch")
            ids.add(entry["digest"])
    return ids


def verify(snapshot):
    snapshot = Path(snapshot).resolve()
    manifest = verify_snapshot(snapshot)
    config_path = snapshot / ("compose.recovery.dpapi" if (snapshot / "compose.recovery.dpapi").exists() else "compose.frozen.dpapi")
    config = json.loads(dpapi(config_path.read_bytes(), decrypt=True))
    validate_config(config, manifest)
    if hashlib.sha256(dpapi((snapshot / ".env.dpapi").read_bytes(), decrypt=True)).hexdigest() != manifest["env_sha256"]:
        raise ValueError("private environment mismatch")
    # Pipe decrypted config through stdin; no plaintext dump or persistent temp file.
    rendered = render_config(config, snapshot)
    result = subprocess.run(["docker", "compose", "-f", "-", "config", "--quiet"],
                            input=rendered.encode(), capture_output=True)
    if result.returncode:
        raise ValueError("frozen Compose validation failed; details withheld to protect secrets")
    image_ids = set()
    with tarfile.open(snapshot / "v1-images.tar") as tar:
        image_ids = archive_image_ids(tar)
    expected = {s.get("recovery_image_id", s["image_id"]) for s in manifest["services"].values()}
    if not expected.issubset(image_ids):
        raise ValueError("image archive does not contain all pinned images")
    return {"snapshot": str(snapshot), "artifact_hashes_valid": True, "DPAPI_roundtrip": True,
            "compose_syntax": "passed", "pinned_images_in_archive": len(expected),
            "restore_executed": False, "restore_rehearsal_completed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.snapshot), ensure_ascii=False))
