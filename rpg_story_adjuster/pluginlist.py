"""The plugin list of a project: `js/plugins.js`, which the RPG Maker editor writes, and which says which plugins
the game loads (`status` true) and which are switched off (`status` false).

`parse_plugin_list` is pure. `read_plugin_list` is the one small boundary that reads the file. The file is read as
data (it is JavaScript only by its first line), never run."""
from __future__ import annotations

import json
import re
from pathlib import Path


_ASSIGNMENT = re.compile(r"^[ \t]*(?:(?:var|let|const)[ \t]+)?\$plugins[ \t]*=\s*", re.MULTILINE)


def _in_block_comment(text: str, position: int) -> bool:
    return text.rfind("/*", 0, position) > text.rfind("*/", 0, position)


def _assigned_list(text: str, start: int):
    """The list assigned from `start`, or None when the value is not a list or the statement goes on after it."""
    try:
        value, end = json.JSONDecoder().raw_decode(text, start)       # the value assigned, whatever it holds
    except (ValueError, RecursionError):                             # damaged, or nested too deeply to read
        return None
    rest = text[end:].lstrip()
    if not isinstance(value, list) or not (rest == "" or rest[0] in ";/"):   # `[] + x` is not a plain list
        return None
    return value


def parse_plugin_list(text: str) -> dict | None:
    """`{plugin name: switched on}` from the text of plugins.js, or None when it does not hold a plugin list
    (the file is something else, or its list is damaged). The list is the value of `$plugins = ...` at the start of
    a line, outside block comments, and must end the statement. An entry that is not an object with a text `name`
    is left out; a `status` that is not exactly `true` counts as switched off, as the engine reads it. A plugin
    named in several entries is on when any of them is on."""
    for match in _ASSIGNMENT.finditer(text):
        if _in_block_comment(text, match.start()):
            continue
        entries = _assigned_list(text, match.end())
        if entries is None:
            continue
        plugins: dict = {}
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                plugins[entry["name"]] = plugins.get(entry["name"], False) or entry.get("status") is True
        return plugins
    return None


def read_plugin_list(data_folder: Path) -> dict | None:
    """The plugin list of the project whose data folder this is (`../js/plugins.js`), or None when the file is
    not there or cannot be read as a plugin list."""
    path = Path(data_folder).parent / "js" / "plugins.js"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    return parse_plugin_list(text)
