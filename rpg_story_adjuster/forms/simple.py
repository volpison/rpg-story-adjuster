"""Battle Processing (301) and the commands that are one word, a name or a number."""
from __future__ import annotations

import re

from rpg_story_adjuster.forms.common import _DECODER, _NUMBER, _is_int
from rpg_story_adjuster.forms.scan import _Scan
from rpg_story_adjuster.textjson import dumps


def _say_301(p):
    if not (isinstance(p, list) and len(p) == 4 and _is_int(p[0]) and _is_int(p[1])
            and type(p[2]) is bool and type(p[3]) is bool):
        return None
    kind, ident, escape, lose = p
    if kind == 0 and ident >= 0:
        who = f"troop={ident}"
    elif kind == 1 and ident >= 0:
        who = f"variable={ident}"
    elif kind == 2 and ident == 0:
        who = "random_encounter"
    else:
        return None
    return f"battle {who} can_escape={'true' if escape else 'false'} can_lose={'true' if lose else 'false'}"


def _unsay_301(line: str):
    if not line.startswith("battle "):
        return None
    try:
        s = _Scan(line).literal("battle ")
        if line.startswith("troop=", s.pos):
            kind, ident = 0, s.literal("troop=").uint()
        elif line.startswith("variable=", s.pos):
            kind, ident = 1, s.literal("variable=").uint()
        else:
            kind, ident = 2, 0
            s.literal("random_encounter")
        escape = s.literal(" can_escape=").boolean()
        lose = s.literal(" can_lose=").boolean()
    except ValueError:
        return None
    return 301, [kind, ident, escape, lose], s.rest


def _say_no_parameters(word: str):
    return lambda p: word if p == [] and type(p) is list else None


def _unsay_word(code: int, word: str):
    def unsay(line: str):
        if line == word or line.startswith(word + " @"):
            return code, [], line[len(word):]
        return None
    return unsay


def _say_name(word: str):
    return lambda p: f"{word} {dumps(p[0])}" if isinstance(p, list) and len(p) == 1 and type(p[0]) is str else None


def _unsay_name(code: int, word: str):
    def unsay(line: str):
        if not line.startswith(word + ' "'):
            return None
        try:
            name, used = _DECODER.raw_decode(line, len(word) + 1)
        except ValueError:
            return None
        return (code, [name], line[used:]) if type(name) is str else None
    return unsay


def _say_number(word: str):
    return lambda p: f"{word} {p[0]}" if isinstance(p, list) and len(p) == 1 and _is_int(p[0]) and p[0] >= 0 else None


def _unsay_number(code: int, word: str):
    pattern = re.compile(re.escape(word) + " " + _NUMBER)

    def unsay(line: str):
        m = pattern.match(line)
        if not m or line[m.end():m.end() + 1].isalnum():
            return None
        return code, [int(m.group(1))], line[m.end():]
    return unsay
