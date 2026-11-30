"""Switch and variable references inside script text and message text. Pure: a string in, references out.

Scripts. A script can read or write a switch or variable only by naming it, and RPG Maker MZ's own API does
that in a few spellings. This module recognises exactly these:

    $gameSwitches.value(10)        $gameVariables.value(10)         read
    $gameSwitches.setValue(10, v)  $gameVariables.setValue(10, v)   write
    $gameSwitches._data[10]        $gameVariables._data[10]         use (read or write)

with a plain whole number as the ID. When the argument is anything else (`$gameVariables.value(x)`,
`value(10 + 1)`) the reference is *dynamic*: reported, with no number, because it may or may not be the ID
that is being looked for. A script that reaches a switch some other way (`var s = $gameSwitches; s.value(10)`)
is not recognised; that limit is stated in every report.

Each script reference also says whether it sits in code, in a comment or in a string, with a small scanner for
JavaScript comments and quoted strings. It does not know regular-expression literals; a quote inside one can
make the text after it look like a string, which only changes the label, never hides a reference.

Message text. `\\V[10]` shows the value of variable 10 (case does not matter). `\\V[\\V[3]]` is dynamic in the
outer code and a plain reference to variable 3 in the inner one. A backslash is an escape only when it is the
last of an odd number of them: `\\\\V[10]` is a backslash followed by the letters "V[10]", not a variable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SWITCH = "switch"
VARIABLE = "variable"

CODE, COMMENT, STRING = "code", "comment", "string"

_CALL = re.compile(r"\$game(Switches|Variables)\s*\.\s*(value|setValue)\s*\(\s*")
_DATA = re.compile(r"\$game(Switches|Variables)\s*\._data\s*\[\s*")
_TEXT_CODE = re.compile(r"(\\+)[Vv]\[")
_WHOLE = re.compile(r"[0-9]+")
_SNIPPET = 60


@dataclass(frozen=True)
class Ref:
    kind: str                 # "switch" or "variable"
    how: str                  # "read", "set" or "uses" in a script; "text" for a message code
    number: int | None        # the ID, or None when it is not a plain whole number (dynamic)
    start: int                # offset in the text of the number (or of the argument when dynamic)
    end: int                  # one past its last character
    snippet: str              # the reference as written, for people
    context: str = CODE       # "code", "comment" or "string" (scripts only)


def script_refs(text: str) -> list:
    """Every reference to a switch or variable in `text`, in order of position."""
    if not isinstance(text, str) or "$game" not in text:
        return []
    contexts = _contexts(text)
    found = []
    for pattern, how_of in ((_CALL, lambda m: "read" if m.group(2) == "value" else "set"),
                            (_DATA, lambda m: "uses")):
        closers = ",)" if pattern is _CALL else "]"
        for m in pattern.finditer(text):
            kind = SWITCH if m.group(1) == "Switches" else VARIABLE
            arg_start = m.end()
            arg_end = _argument_end(text, arg_start, closers)
            if arg_end is None:                                   # the text ends inside the call
                found.append(Ref(kind, how_of(m), None, arg_start, len(text), _snippet(text, m.start(), len(text)),
                                 contexts[m.start()]))
                continue
            raw = text[arg_start:arg_end]
            stripped = raw.strip()
            lead = len(raw) - len(raw.lstrip())
            number = _to_int(stripped) if _WHOLE.fullmatch(stripped) else None
            start = arg_start + lead
            end = start + len(stripped) if number is not None else arg_end
            found.append(Ref(kind, how_of(m), number, start, end, _snippet(text, m.start(), arg_end + 1),
                             contexts[m.start()]))
    return sorted(found, key=lambda r: r.start)


def text_refs(text: str) -> list:
    """Every `\\V[n]` in message text: a reference to variable n, or a dynamic one."""
    if not isinstance(text, str) or "\\" not in text:
        return []
    found = []
    for m in _TEXT_CODE.finditer(text):
        if len(m.group(1)) % 2 == 0:                              # an escaped backslash, not a code
            continue
        open_end = m.end()
        digits = re.match(r"([0-9]+)\]", text[open_end:])
        number = _to_int(digits.group(1)) if digits else None
        if number is not None:
            found.append(Ref(VARIABLE, "text", number, open_end, open_end + len(digits.group(1)),
                             text[m.end() - 3:open_end + digits.end()]))
        else:
            found.append(Ref(VARIABLE, "text", None, open_end, min(len(text), open_end + 10),
                             text[m.end() - 3:open_end + 10]))
    return found


# --------------------------------------------------------------------------------------------

def _to_int(digits: str):
    """The number, or None when Python refuses a very long run of digits (then it is not a usable ID anyway)."""
    try:
        return int(digits)
    except ValueError:
        return None


def _snippet(text: str, start: int, end: int) -> str:
    s = text[start:end].replace("\n", " ")
    return s if len(s) <= _SNIPPET else s[:_SNIPPET - 3] + "..."


def _argument_end(text: str, pos: int, closers: str):
    """The index of the `,` or `)` (or `]`) that ends the argument starting at `pos`, or None."""
    depth = 0
    i = pos
    while i < len(text):
        c = text[i]
        if c in "\"'`":
            i = _string_end(text, i)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0 and c in closers:
                return i
            depth -= 1
        elif c == "," and depth == 0 and c in closers:
            return i
        i += 1
    return None


def _string_end(text: str, start: int) -> int:
    """The index just after the quoted string that opens at `start` (or the end of the text)."""
    quote = text[start]
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == quote:
            return i + 1
        i += 1
    return len(text)


def _contexts(text: str) -> list:
    """For each character, "code", "comment" or "string". The `${...}` of a template literal is code."""
    out = [CODE] * len(text)
    _scan_code(text, 0, out, False)
    return out


def _scan_code(text: str, i: int, out: list, in_substitution: bool) -> int:
    """Label code from `i`; stop after the `}` that closes a template substitution (when `in_substitution`)."""
    n = len(text)
    depth = 0
    while i < n:
        c = text[i]
        if c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out[i:j] = [COMMENT] * (j - i)
            i = j
        elif c == "/" and text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out[i:j] = [COMMENT] * (j - i)
            i = j
        elif c == "`":
            i = _scan_template(text, i, out)
        elif c in "\"'":
            j = _string_end(text, i)
            out[i:j] = [STRING] * (j - i)
            i = j
        elif in_substitution and c == "{":
            depth += 1
            i += 1
        elif in_substitution and c == "}":
            if depth == 0:
                return i + 1
            depth -= 1
            i += 1
        else:
            i += 1
    return n


def _scan_template(text: str, start: int, out: list) -> int:
    """Label a template literal that opens at `start`: its text is a string, its `${...}` is code."""
    n = len(text)
    i = start + 1
    out[start] = STRING
    while i < n:
        c = text[i]
        if c == "\\":
            out[i:i + 2] = [STRING] * len(out[i:i + 2])
            i += 2
        elif c == "`":
            out[i] = STRING
            return i + 1
        elif c == "$" and text.startswith("${", i):
            out[i:i + 2] = [STRING, STRING]
            i = _scan_code(text, i + 2, out, True)
        else:
            out[i] = STRING
            i += 1
    return n
