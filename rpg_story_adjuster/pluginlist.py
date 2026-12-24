"""The plugin list of a project: `js/plugins.js`, which the RPG Maker editor writes, and which says which plugins
the game loads (`status` true) and which are switched off (`status` false).

`parse_plugin_list` is pure. `read_plugin_list` is the one small boundary that reads the file. The file is read as
data (it is JavaScript only by its first line), never run."""
from __future__ import annotations

import json
from pathlib import Path


def parse_plugin_list(text: str) -> dict | None:
    """`{plugin name: switched on}` from the text of plugins.js, or None when it does not hold a plugin list
    (the file is something else, or its list is damaged). An entry that is not an object with a text `name` is
    left out; a `status` that is not exactly `true` counts as switched off, as the engine reads it."""
    name = text.find("$plugins")
    equals = text.find("=", name) if name >= 0 else -1
    if equals < 0:
        return None
    start = equals + 1
    while start < len(text) and text[start].isspace():
        start += 1
    try:
        entries, _ = json.JSONDecoder().raw_decode(text, start)       # the value assigned, whatever it holds
    except (ValueError, RecursionError):                             # damaged, or nested too deeply to read
        return None
    if not isinstance(entries, list):
        return None
    plugins: dict = {}
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            plugins[entry["name"]] = entry.get("status") is True
    return plugins


def read_plugin_list(data_folder: Path) -> dict | None:
    """The plugin list of the project whose data folder this is (`../js/plugins.js`), or None when the file is
    not there or cannot be read as a plugin list."""
    path = Path(data_folder).parent / "js" / "plugins.js"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    return parse_plugin_list(text)
