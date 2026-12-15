"""The few things the window remembers between runs, in one small JSON file in the user's own settings folder
(not in any game project). Pure: no Qt. A missing or damaged file is the same as no settings."""
from __future__ import annotations

import json
import os
import tempfile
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


FILE_TYPE = "rpg-story-adjuster-window-settings"
SCHEMA_VERSION = 1                 # the version this program writes
_META = ("file_type", "schema_version", "min_reader_version")


def _read() -> tuple[dict, bool]:
    """(the settings, whether the file is from a newer program and must be left alone)."""
    try:
        value = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, False
    if not isinstance(value, dict):
        return {}, False
    if value.get("file_type", FILE_TYPE) != FILE_TYPE:
        return {}, True                                      # someone else's file: do not overwrite it
    needed = value.get("min_reader_version", 1)
    if isinstance(needed, int) and needed > SCHEMA_VERSION:
        return {}, True                                      # written by a newer program: ask again, never overwrite
    return value, False


def refusal() -> str:
    """A sentence when the settings file on disk is from a newer program or of another kind (it is then left as it
    is), else an empty string."""
    _, refused = _read()
    if not refused:
        return ""
    return (f"The settings file {settings_path()} was written by a newer version of this program or is not a "
            "settings file of this program, so it is left as it is. Update the program, or move that file away "
            "to start afresh.")


def load() -> dict:
    """The settings (unknown keys included). A missing, damaged, foreign or newer file is the same as none."""
    values, refused = _read()
    return {} if refused else {k: v for k, v in values.items() if k not in _META}


def save(values: dict) -> bool:
    """Write the settings; False when that was not possible (the window then simply asks again next time), also
    when the file on disk is from a newer program, which is left as it is."""
    _, refused = _read()
    if refused:
        return False
    path = settings_path()
    document = {**values, "file_type": FILE_TYPE, "schema_version": SCHEMA_VERSION, "min_reader_version": 1}
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        temporary = Path(name)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(document, indent=2, sort_keys=True))
        os.replace(temporary, path)
    except OSError:
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass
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
