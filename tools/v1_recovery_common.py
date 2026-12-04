"""Local recovery primitives. Private files use Windows current-user DPAPI, never stdout."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import subprocess

PRIVATE_PREFIX = b"PICKWEAR-DPAPI-V1\0"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dpapi(data, decrypt=False):
    if os.name != "nt":
        raise RuntimeError("DPAPI requires original Windows user/machine")
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]
    if decrypt:
        if not data.startswith(PRIVATE_PREFIX):
            raise ValueError("invalid private envelope")
        data = data[len(PRIVATE_PREFIX):]
    buffer = ctypes.create_string_buffer(data)
    source, target = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), Blob()
    function = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    ok = function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
    if not ok:
        raise OSError("DPAPI operation failed")
    try:
        result = ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)
    return result if decrypt else PRIVATE_PREFIX + result


def private_write(path, data):
    encrypted = dpapi(data)
    if dpapi(encrypted, decrypt=True) != data:
        raise ValueError("private roundtrip failed")
    with Path(path).open("xb") as output:
        output.write(encrypted)


def run(args):
    result = subprocess.run(args, capture_output=True, check=False)
    if result.returncode:
        # Docker/Compose errors can contain interpolated values: do not dump them.
        raise RuntimeError("command failed: " + args[0] + " (output withheld)")
    return result.stdout


def restrict_directory(path):
    import csv
    row = next(csv.reader(run(["whoami", "/user", "/fo", "csv", "/nh"]).decode().strip().splitlines()))
    sid = row[-1]
    run(["icacls", str(path), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"])


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)


def verify_snapshot(root):
    root = Path(root).resolve()
    manifest = json.loads((root / "recovery_manifest.json").read_text(encoding="utf-8"))
    for name, record in manifest["files"].items():
        file = (root / name).resolve()
        if not file.is_relative_to(root) or digest(file) != record["sha256"]:
            raise ValueError("recovery artifact mismatch: " + name)
    return manifest
