"""Which plugin commands a project uses, and how often.

Pure and read-only: `plugin_commands(walk)` counts the plugin commands (MZ: command 357, `[plugin, command, text,
{arguments}]`; MV style: command 356, one line of text) in the command lists of a walk, and `render` makes the
console text. It is the list a person needs to say what the plugin commands of their game do (the lint rules
cannot read them), before anything is written about any of them."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from rpg_story_adjuster.model import COMMANDS, Walk
from rpg_story_adjuster.plugineffects import FILE_TYPE, SCHEMA_VERSION, WORDS

PLUGIN_COMMAND, PLUGIN_COMMAND_MV = 357, 356
_EXAMPLE_LIMIT = 600          # characters of an example's arguments that are shown
UNREADABLE = "(unreadable)"
_PLACES = 3                   # places shown for a command when one plugin is asked for


@dataclass
class Kind:
    """One plugin command: the same plugin and command name."""
    plugin: str                 # the name as shown (a very long one is cut)
    command: str
    name: str = ""              # the name as it is written in the events: what the plugin list is asked for
    command_name: str = ""      # the command name as it is written (what the effects file is asked for)
    count: int = 0
    arguments: list = field(default_factory=list)       # argument names, in the order they were first seen
    example: object = None                              # the arguments of the first use
    places: list = field(default_factory=list)          # the first few places, as the lint writes them


@dataclass(frozen=True)
class PluginReport:
    lists: int = 0
    kinds: tuple = ()           # Kind, the most used first
    mv_style: tuple = ()        # (first word of the line, uses, first place), the most used first
    total: int = 0              # all uses of MZ plugin commands


def _clean(value, limit: int = 80) -> str:
    """A name as one safe line: no line breaks or control characters, and not endless."""
    text = value if isinstance(value, str) else repr(value)
    text = "".join(ch if ch.isprintable() else " " for ch in text).strip() or "(empty)"
    return text if len(text) <= limit else text[:limit - 1] + "…"


def plugin_commands(walk: Walk) -> PluginReport:
    kinds: dict = {}
    mv: dict = {}
    lists = 0
    for cl in walk.lists:
        if cl.kind != COMMANDS:
            continue
        lists += 1
        for record in cl.records:
            if record.code == PLUGIN_COMMAND:
                params = record.params
                name = params[0] if params and isinstance(params[0], str) else None
                plugin = _clean(params[0]) if params else UNREADABLE
                command = _clean(params[1]) if len(params) > 1 else UNREADABLE
                raw = name if name is not None else plugin       # "" is a name too; "(empty)" is only how it shows
                raw_command = params[1] if len(params) > 1 and isinstance(params[1], str) else command
                kind = kinds.setdefault((raw, raw_command), Kind(plugin, command, raw, raw_command))
                kind.count += 1
                args = params[3] if len(params) > 3 and isinstance(params[3], dict) else {}
                for name in args:
                    if name not in kind.arguments:
                        kind.arguments.append(name)
                if kind.count == 1:
                    kind.example = args
                if len(kind.places) < _PLACES:
                    kind.places.append(cl.label)
            elif record.code == PLUGIN_COMMAND_MV:
                text = record.params[0] if record.params and isinstance(record.params[0], str) else ""
                word = _clean(text.split(None, 1)[0]) if text.split() else "(empty)"
                uses, first = mv.get(word, (0, cl.label))
                mv[word] = (uses + 1, first)
    ordered = sorted(kinds.values(), key=lambda k: (-k.count, k.plugin, k.command))
    mv_style = tuple(sorted(((w, n, p) for w, (n, p) in mv.items()), key=lambda t: (-t[1], t[0])))
    return PluginReport(lists, tuple(ordered), mv_style, sum(k.count for k in ordered))


def _status(name: str, installed: dict | None) -> str:
    if installed is None:
        return ""
    return "MISSING" if name not in installed else ("on" if installed[name] else "OFF")


def _touches(kind: Kind, effects) -> str:
    """What the plugin effects file says this command can touch, in the words of the file."""
    touches = effects.touches(kind.name, kind.command_name or kind.command)
    if touches is None:
        return "unknown"
    return ", ".join(word for word in WORDS if word in touches) or "nothing"


def template(report: PluginReport) -> dict:
    """A starting plugin effects file: every plugin and command the events call, none of them declared."""
    plugins: dict = {}
    for kind in sorted(report.kinds, key=lambda k: (k.name, k.command_name or k.command)):
        if UNREADABLE in (kind.name, kind.command_name or kind.command):
            continue                                      # no real name to write down
        arguments = ", ".join(_clean(a, 30) for a in kind.arguments)
        entry: dict = {"note": f"used {kind.count} times; arguments: {arguments}" if arguments
                       else f"used {kind.count} times"}
        plugins.setdefault(kind.name, {"commands": {}})["commands"][kind.command_name or kind.command] = entry
    return {"file_type": FILE_TYPE, "schema_version": SCHEMA_VERSION, "min_reader_version": SCHEMA_VERSION,
            "plugins": plugins}


def render(report: PluginReport, plugin: str | None = None, installed: dict | None = None,
           effects=None) -> list:
    """The report as lines. With `plugin`, only that plugin: each of its commands with an example of its arguments
    and the first places it is used. `installed` is {plugin name: switched on} from the project's plugin list: with
    it every plugin gets a status, `on`, `OFF` (switched off) or `MISSING` (not in the list, so its commands do
    nothing). `effects` is a `PluginEffects` (see plugineffects.py): with it every command also says what it can
    touch."""
    if plugin is not None:
        kinds = [k for k in report.kinds if k.name == plugin] or [k for k in report.kinds if k.plugin == plugin]
        status = _status(kinds[0].name if kinds else plugin, installed)       # a display name for two raw names: first
        lines = [f"Plugin {plugin}{f' ({status})' if status else ''}: {sum(k.count for k in kinds)} uses of "
                 f"{len(kinds)} different commands (in {report.lists} command lists; nothing was changed)."]
        if status in ("MISSING", "OFF"):
            lines.append("The game does nothing for a command of a plugin that is switched off." if status == "OFF" else
                         "The game does nothing for a command of a plugin that is not in the plugin list, unless "
                         "a plugin registers its commands under this name.")
        for kind in kinds:
            lines.append("")
            lines.append(f"{kind.command}: {kind.count} uses")
            lines.append("  arguments: " + (", ".join(_clean(a) for a in kind.arguments) or "none"))
            if effects is not None:
                lines.append(f"  touches (your plugin effects file): {_touches(kind, effects)}")
                note = effects.notes.get((kind.name, kind.command_name or kind.command))
                if note:
                    lines.append("  note (your file): " + _clean(note, _EXAMPLE_LIMIT))
            example = json.dumps(kind.example, ensure_ascii=False, default=str)
            if len(example) > _EXAMPLE_LIMIT:
                example = example[:_EXAMPLE_LIMIT] + "…"
            lines.append(f"  an example: {example}")
            lines.extend(f"  used in: {place}" for place in kind.places)
        return lines
    lines = [f"Looked at {report.lists} command lists: {report.total} plugin commands of {len(report.kinds)} "
             "different kinds. Nothing was changed."]
    if report.kinds:
        width = min(max(len(k.plugin) for k in report.kinds), 40)
        name = min(max(len(k.command) for k in report.kinds), 40)
        lines.append("")
        state = 8 if installed is not None else 0
        head = f"{'Times':>7}  {'Plugin':<{width}}  " + (f"{'Status':<{state}}  " if state else "")
        touch = {id(k): _touches(k, effects) for k in report.kinds} if effects is not None else {}
        wide = max((len(t) for t in touch.values()), default=0)
        lines.append(f"{head}{'Command':<{name}}  " + (f"{'Touches':<{wide}}  " if touch else "") + "Arguments")
        for kind in report.kinds:
            arguments = ", ".join(_clean(a, 30) for a in kind.arguments)
            status = f"{_status(kind.name, installed):<{state}}  " if state else ""
            touches = f"{touch[id(kind)]:<{wide}}  " if touch else ""
            lines.append(f"{kind.count:>7}  {kind.plugin:<{width}}  {status}{kind.command:<{name}}  "
                         f"{touches}{arguments}".rstrip())
    if report.mv_style:
        lines.append("")
        lines.append(f"Plugin commands in the old style (a line of text), by their first word: "
                     f"{sum(n for _, n, _ in report.mv_style)} uses of {len(report.mv_style)} different ones.")
        lines.append(f"{'Times':>7}  First word")
        lines.extend(f"{n:>7}  {word}   (first: {place})" for word, n, place in report.mv_style)
    if not report.kinds and not report.mv_style:
        lines.append("There are no plugin commands in this project.")
    lines.append("")
    if installed is None:
        lines.append("The plugin list of the project (js/plugins.js, next to the data folder) was not found, so "
                     "no status is shown.")
    else:
        missing = sorted({k.plugin for k in report.kinds if k.name not in installed})
        off = sorted({k.plugin for k in report.kinds if installed.get(k.name) is False})
        if missing:
            lines.append("MISSING: " + ", ".join(missing) + ". Events call them, but they are not in the plugin list, "
                         "so the game does nothing for those commands, unless a plugin registers them under another "
                         "name.")
        if off:
            lines.append("OFF: " + ", ".join(off) + ". Events call them, but they are switched off.")
    if effects is not None and report.kinds:
        unknown = sum(1 for k in report.kinds if _touches(k, effects) == "unknown")
        lines.append(f"Touches: what your plugin effects file says each command can touch ({', '.join(WORDS)}). "
                     f"'nothing' means none of those; 'unknown' means the file does not say: {unknown} of "
                     f"{len(report.kinds)} kinds.")
    lines.append("To see a plugin's commands with an example of each, add --plugin NAME.")
    return lines
