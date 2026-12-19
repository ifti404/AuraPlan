"""Small user preferences stored beside the profile registry."""
from __future__ import annotations

import json
import os
from pathlib import Path

from database import DEFAULT_DB_PATH


def path() -> Path:
    return Path(DEFAULT_DB_PATH).parent / "ui.json"


def load() -> dict:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def get(key: str, default=None):
    return load().get(key, default)


def set_value(key: str, value) -> None:
    data = load()
    data[key] = value
    target = path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, target)
    except OSError:
        pass
