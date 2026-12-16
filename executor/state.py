"""Small settings the helper remembers between runs (for example the default calendar)."""

from __future__ import annotations

import json
import os
from pathlib import Path

_PATH = Path(os.environ.get("EVE_EXECUTOR_STATE", Path(__file__).parent / "state.json"))


def _read() -> dict:
    try:
        data = json.loads(_PATH.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def get(key: str, default=None):
    return _read().get(key, default)


def put(key: str, value) -> None:
    data = _read()
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    _PATH.write_text(json.dumps(data, indent=1))
