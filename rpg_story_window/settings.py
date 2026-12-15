"""The few things the window remembers between runs, in one small JSON file in the user's own settings folder
(not in any game project). Pure: no Qt. A missing or damaged file is the same as no settings."""
from __future__ import annotations

import json
import os
from pathlib import Path

FOLDER_NAME = "rpg-story-adjuster"
FILE_NAME = "window.json"


def settings_path() -> Path:
    """`%APPDATA%` on Windows, `$XDG_CONFIG_HOME` or `~/.config` elsewhere; `RPGSA_CONFIG` overrides it (tests)."""
    override = os.environ.get("RPGSA_CONFIG")
    if override:
        return Path(override) / FILE_NAME
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / FOLDER_NAME / FILE_NAME


def load() -> dict:
    try:
        value = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def save(values: dict) -> bool:
    """Write the settings; False when that was not possible (the window then simply asks again next time)."""
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(values, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        return False
    return True


def get(key: str, default=None):
    return load().get(key, default)


def put(key: str, value) -> bool:
    values = load()
    if value is None:
        values.pop(key, None)
    else:
        values[key] = value
    return save(values)
