"""The plugin effects file: what the person who knows the project says each plugin command can touch.

Design: docs/technical/plugin-effects.md. The file is read as data, never run, and only read: nothing here writes.
`parse_plugin_effects` is pure; `read_plugin_effects` is the one small boundary that finds and reads the file.

A command that the file does not declare is unknown (`touches` returns None). Nothing in this module turns an
error into "harmless": a file that is found but cannot be used stops with an `EffectsError` whose message says what
happened and what to do."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FILE_TYPE = "rpg-story-adjuster-plugin-effects"
SCHEMA_VERSION = 1                       # the newest format this reader understands
FILE_NAME = "rpgsa-plugin-effects.json"  # the one place that is searched: the project folder
WORDS = ("pictures", "switches", "variables", "music", "common-events", "scene")   # closed; grows only by a new version
ANY_OTHER = "*"                          # names every command of a plugin that is not named
MAX_BYTES = 5_000_000


class EffectsError(Exception):
    """The plugin effects file cannot be used. The message is meant to be shown as it is."""


@dataclass(frozen=True)
class PluginEffects:
    """`declared[(plugin, command)]` is a frozenset of WORDS, or None for a command that is named but says nothing."""
    declared: dict
    notes: dict

    def touches(self, plugin: str, command: str):
        """The set of WORDS this command can touch, or None when the file does not say (unknown)."""
        if (plugin, command) in self.declared:
            return self.declared[(plugin, command)]
        return self.declared.get((plugin, ANY_OTHER))

    def count(self) -> int:
        """How many commands (counting each `*` once) have a declared answer."""
        return sum(1 for value in self.declared.values() if value is not None)


def _no_duplicates(pairs: list) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise EffectsError(f"The name {key!r} is written twice in the same place. Keep one of them.")
        result[key] = value
    return result


def _whole_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def parse_plugin_effects(text: str, source: str = "The plugin effects file") -> PluginEffects:
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates)
    except EffectsError as e:
        raise EffectsError(f"{source}: {e}") from None
    except json.JSONDecodeError as e:
        raise EffectsError(f"{source} is not valid JSON (line {e.lineno}, column {e.colno}: {e.msg}). Fix that place, "
                           "or take the file away.") from None
    except RecursionError:
        raise EffectsError(f"{source} is nested too deeply to read. Take the file away or write it again.") from None
    if not isinstance(data, dict) or data.get("file_type") != FILE_TYPE:
        raise EffectsError(f'{source} is not a plugin effects file: it should say "file_type": "{FILE_TYPE}". '
                           "Check that this is the right file.")
    version, needed = data.get("schema_version"), data.get("min_reader_version", data.get("schema_version"))
    if not _whole_number(version) or not _whole_number(needed) or version < 1 or needed < 1:
        raise EffectsError(f'{source} needs "schema_version" and "min_reader_version" to be whole numbers from 1.')
    if needed > SCHEMA_VERSION:
        raise EffectsError(f"{source} was written for a newer version of this tool (it needs reader version "
                           f"{needed}; this tool reads up to {SCHEMA_VERSION}). Update the tool, or use an older file.")
    plugins = data.get("plugins", {})
    if not isinstance(plugins, dict):
        raise EffectsError(f'{source}: "plugins" should be an object with one entry per plugin.')
    declared: dict = {}
    notes: dict = {}
    for plugin, entry in plugins.items():
        commands = entry.get("commands", {}) if isinstance(entry, dict) else None
        if not isinstance(commands, dict):
            raise EffectsError(f'{source}: the plugin {plugin!r} should be an object with a "commands" object.')
        for command, effect in commands.items():
            where = f"the command {command!r} of the plugin {plugin!r}"
            if not isinstance(effect, dict):
                raise EffectsError(f"{source}: {where} should be an object, for example "
                                   '{ "touches": [] }.')
            touches = effect.get("touches")
            if touches is None:
                declared[(plugin, command)] = None
            else:
                if not isinstance(touches, list) or not all(isinstance(word, str) for word in touches):
                    raise EffectsError(f'{source}: "touches" of {where} should be a list of words.')
                unknown = [word for word in touches if word not in WORDS]
                if unknown:
                    raise EffectsError(f"{source}: {where} says it touches {unknown[0]!r}, which is not a word this "
                                       f"tool knows. The words are: {', '.join(WORDS)}.")
                declared[(plugin, command)] = frozenset(touches)
            if "note" in effect:
                if not isinstance(effect["note"], str):
                    raise EffectsError(f'{source}: "note" of {where} should be text.')
                notes[(plugin, command)] = effect["note"]
    return PluginEffects(declared, notes)


def read_plugin_effects(project_folder: Path, explicit: Path | str | None = None):
    """`(effects, path)` for the file to use, or None when there is none.

    `explicit` (the command line) is the only file looked at when given, and must exist. Otherwise the one file
    `rpgsa-plugin-effects.json` in `project_folder` (the folder that holds `data` and `js`), if it is there. A file
    that is found but cannot be read or used raises EffectsError."""
    if explicit is not None:
        path = Path(explicit)
    else:
        path = Path(project_folder) / FILE_NAME
        if not path.exists():
            return None
    source = f"The plugin effects file {path}"
    try:
        if not path.is_file():
            raise EffectsError(f"{source} is not a file (or is not there). Check the name.")
        if path.stat().st_size > MAX_BYTES:
            raise EffectsError(f"{source} is larger than {MAX_BYTES // 1_000_000} MB, which is too much for a list of "
                               "plugin commands. Check that it is the right file.")
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        raise EffectsError(f"{source} could not be read as text (UTF-8). Check that it is the right file and that "
                           "nothing else has it open.") from None
    return parse_plugin_effects(text, source), path
