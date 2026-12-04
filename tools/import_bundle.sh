#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ -n "${PYTHON:-}" ]]; then runner="$PYTHON"; elif [[ -x .venv/Scripts/python.exe ]]; then runner=.venv/Scripts/python.exe; elif [[ -x .venv/bin/python ]]; then runner=.venv/bin/python; else runner=python3; fi
exec "$runner" -X utf8 tools/import_bundle.py "$@"
