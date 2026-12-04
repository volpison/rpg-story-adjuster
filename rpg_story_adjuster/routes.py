"""Set Movement Route (205) as text, in both directions. Pure.

The command's route lives in its parameters `[character, {"list", "repeat", "skippable", "wait"}]` and the
editor repeats every route command in a Show-lines continuation (505), one line each, except the final
`{"code": 0}`. The text writes the route once:

    set movement route character=-1 repeat=false skippable=false wait=true
      move down
      wait 30
      switch ON 5
    end route

and the 505 lines are rebuilt from it. `say_route` returns lines only if `build` rebuilds exactly the
parameters and continuation it was given (so a file where the 505 lines differ from the route, or a route
command of an unusual shape, stays `raw`). A route command that has no word, or whose object is not the
canonical shape, is written `raw` followed by the whole object as JSON.
"""

from __future__ import annotations

import json
import re

from . import forms
from .patch import same_json
from .textjson import dumps

HEAD = "set movement route"
END = "end route"

_ON_OFF = {0: "ON", 1: "OFF"}

# route commands without parameters: code -> words
_WORDS = {
    1: "move down", 2: "move left", 3: "move right", 4: "move up",
    5: "move lower left", 6: "move lower right", 7: "move upper left", 8: "move upper right",
    9: "move random", 10: "move toward player", 11: "move away from player", 12: "step forward", 13: "step backward",
    16: "turn down", 17: "turn left", 18: "turn right", 19: "turn up",
    20: "turn right 90", 21: "turn left 90", 22: "turn 180", 23: "turn 90 random", 24: "turn random",
    25: "turn toward player", 26: "turn away from player",
    31: "walking animation ON", 32: "walking animation OFF", 33: "stepping animation ON", 34: "stepping animation OFF",
    35: "direction fix ON", 36: "direction fix OFF", 37: "through ON", 38: "through OFF",
    39: "transparent ON", 40: "transparent OFF",
}
_BY_WORDS = {words: code for code, words in _WORDS.items()}

# route commands with parameters: code -> (say, unsay) from the same declarations as the event commands
_PARAMETERS = {
    14: forms.declare(14, "jump", (("int", "x"), ("int", "y"))),
    15: forms.declare(15, "wait", (("uint", None),)),
    27: forms.declare(27, "switch ON", (("uint", None),)),
    28: forms.declare(28, "switch OFF", (("uint", None),)),
    29: forms.declare(29, "speed", (("uint", None),)),
    30: forms.declare(30, "frequency", (("uint", None),)),
    41: forms.declare(41, "image", (("str", None), ("uint", "index"))),
    42: forms.declare(42, "opacity", (("uint", None),)),
    43: forms.declare(43, "blend", (({0: "normal", 1: "additive", 2: "multiply", 3: "screen"}, None),)),
    44: forms.declare(44, "play se", (("audio", None),)),
    45: forms.declare(45, "script", (("str", None),)),
}


def _is_int(v) -> bool:
    return type(v) is int


# The editor writes a route command with `"indent": null`. Files from other tools have `"indent": 0` (or another
# number) or no `indent` key at all; those are written with a suffix so they read back exactly.
_INDENT_SUFFIX = re.compile(r" @(?:indent=(0|-?[1-9][0-9]*)|noindent)$")


def _shape(obj, has_parameters: bool):
    """The suffix for a command object whose keys are `code`, `parameters` (if any) and maybe `indent`, or None."""
    keys = ["code", "parameters"] if has_parameters else ["code"]
    if list(obj) == keys + ["indent"]:
        indent = obj["indent"]
        if indent is None:
            return ""
        return f" @indent={indent}" if _is_int(indent) else None
    return " @noindent" if list(obj) == keys else None


def say_command(obj) -> str:
    """The line for one route command: its words, or `raw` and the object as JSON."""
    if isinstance(obj, dict) and _is_int(obj.get("code")):
        code = obj["code"]
        if code in _WORDS:
            suffix = _shape(obj, False)
            if suffix is not None:
                return _WORDS[code] + suffix
        if code in _PARAMETERS and "parameters" in obj:
            suffix = _shape(obj, True)
            if suffix is not None:
                line = _PARAMETERS[code][0](obj["parameters"])
                if line is not None:
                    return line + suffix
    return "raw " + dumps(obj, compact=True)


def unsay_command(line: str):
    """The route command object for a line, or None if the line is not one."""
    if line.startswith("raw "):
        try:
            obj = json.loads(line[4:])
        except ValueError:
            return None
        return obj if isinstance(obj, dict) else None
    m = _INDENT_SUFFIX.search(line)
    body = line[:m.start()] if m else line
    indent = {} if m and m.group(0) == " @noindent" else {"indent": int(m.group(1)) if m else None}
    if body in _BY_WORDS:
        return {"code": _BY_WORDS[body], **indent}
    for code, (_, unsay) in _PARAMETERS.items():
        read = unsay(body)
        if read is not None and read[2] == "":
            return {"code": code, "parameters": read[1], **indent}
    return None


_HEAD = re.compile(rf"{HEAD} character=(0|-?[1-9][0-9]*) repeat=(true|false) skippable=(true|false) wait=(true|false)"
                   r"( list_last)?")


def unsay_head(line: str):
    """`(character, repeat, skippable, wait, list_last, rest)` for a head line, `rest` being what follows (the
    extras). `list_last` is True for a route whose object has its `list` key after the flags (written
    ` list_last`), as files from some other tools have it."""
    m = _HEAD.match(line)
    if not m:
        return None
    flags = [word == "true" for word in m.groups()[1:4]]
    return (int(m.group(1)), *flags, m.group(5) is not None, line[m.end():])


def build(character: int, repeat: bool, skippable: bool, wait: bool, list_last: bool, commands: list):
    """The parameters and the continuation (505) parameters of a route made of these command objects."""
    route = {"list": [*commands, {"code": 0}], "repeat": repeat, "skippable": skippable, "wait": wait}
    if list_last:
        route["list"] = route.pop("list")
    return [character, route], [[command] for command in commands]


def say_route(parameters, continuation):
    """The lines (head, one per route command, `end route`) or None if they would not rebuild exactly."""
    try:
        character, route = parameters
        list_last = type(route) is dict and list(route) == ["repeat", "skippable", "wait", "list"]
        if not (_is_int(character) and type(route) is dict
                and (list_last or list(route) == ["list", "repeat", "skippable", "wait"])
                and type(route["list"]) is list and route["list"] and route["list"][-1] == {"code": 0}
                and all(type(route[k]) is bool for k in ("repeat", "skippable", "wait"))):
            return None
        commands = route["list"][:-1]
    except (TypeError, ValueError):
        return None
    lines = [f"{HEAD} character={character} repeat={'true' if route['repeat'] else 'false'} "
             f"skippable={'true' if route['skippable'] else 'false'} wait={'true' if route['wait'] else 'false'}"
             + (" list_last" if list_last else "")]
    lines += [say_command(c) for c in commands]
    lines.append(END)
    if not _rebuilds(lines, parameters, continuation):
        return None
    return lines


def _rebuilt(lines):
    head = unsay_head(lines[0])
    if head is None or head[5] != "" or lines[-1] != END:
        return None
    commands = [unsay_command(line) for line in lines[1:-1]]
    if any(c is None for c in commands):
        return None
    return build(*head[:5], commands)


def _rebuilds(lines, parameters, continuation) -> bool:
    rebuilt = _rebuilt(lines)
    return rebuilt is not None and same_json(rebuilt[0], parameters) and same_json(rebuilt[1], list(continuation))
