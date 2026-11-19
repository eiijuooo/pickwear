"""Non-secret runtime settings; no raw data or source DB access."""
import os
from pathlib import Path

DEFAULT_MODES = {"CATEGORY": "filter", "SUB_CATEGORY": "filter", "GENDER": "filter",
                 "COLOR_MAIN": "soft", "FIT": "soft", "SEASON": "soft"}
VALID_MODES = {"filter", "soft", "off"}
DEFAULT_PORT = 8002


def modes_from_env():
    modes = {key: os.environ.get("ATTR_MODE_" + key, value) for key, value in DEFAULT_MODES.items()}
    if any(value not in VALID_MODES for value in modes.values()):
        raise ValueError("invalid_attribute_mode")
    return modes


def data_path():
    return Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[1] / "data")).resolve()
