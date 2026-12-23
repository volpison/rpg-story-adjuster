"""Conditional Branch (111): the `if ...` conditions."""
from __future__ import annotations

import re

from rpg_story_adjuster.forms.common import _DECODER, _INT, _NUMBER, _is_int
from rpg_story_adjuster.forms.scan import _Scan, _word
from rpg_story_adjuster.textjson import dumps


_COMPARISONS = ("==", ">=", "<=", ">", "<", "!=")


_IF_SWITCH = re.compile(rf"if switch {_NUMBER} is (ON|OFF)")


_IF_VARIABLE = re.compile(rf"if variable {_NUMBER} (==|>=|<=|!=|>|<) (?:variable {_NUMBER}|{_INT})")


_FACING = {2: "down", 4: "left", 6: "right", 8: "up"}


_GOLD_COMPARISONS = (">=", "<=", "<")


_BUTTON_STATE = {0: "pressed", 1: "triggered", 2: "repeated"}


def _say_111(p):
    if not (isinstance(p, list) and len(p) >= 2 and _is_int(p[0])):
        return None
    kind = p[0]
    if kind == 0:
        if len(p) == 3 and _is_int(p[1]) and _is_int(p[2]) and p[1] >= 0 and p[2] in (0, 1):
            return f"if switch {p[1]} is {'ON' if p[2] == 0 else 'OFF'}"
    elif kind == 1:
        if len(p) == 5 and all(_is_int(v) for v in p[1:]):
            _, variable, operand_type, operand, comparison = p
            if variable >= 0 and 0 <= comparison < len(_COMPARISONS):
                if operand_type == 0:
                    return f"if variable {variable} {_COMPARISONS[comparison]} {operand}"
                if operand_type == 1 and operand >= 0:
                    return f"if variable {variable} {_COMPARISONS[comparison]} variable {operand}"
    elif kind == 12:
        if len(p) == 2 and type(p[1]) is str:
            return "if script " + dumps(p[1])
    elif kind == 11:                                        # [11, button, 0 pressed | 1 triggered | 2 repeated]
        if len(p) == 3 and type(p[1]) is str and _is_int(p[2]):
            return f"if button {dumps(p[1])} is {_word(_BUTTON_STATE, p[2])}"
    elif kind == 2:                                         # [2, "A".."D", 0 ON | 1 OFF]
        if len(p) == 3 and type(p[1]) is str and _is_int(p[2]) and p[2] in (0, 1):
            return f"if self switch {dumps(p[1])} is {'ON' if p[2] == 0 else 'OFF'}"
    elif kind == 6:                                         # [6, character, direction]
        if len(p) == 3 and _is_int(p[1]) and _is_int(p[2]):
            return f"if character {p[1]} faces {_word(_FACING, p[2])}"
    elif kind == 7:                                         # [7, amount, 0 >= | 1 <= | 2 <]
        if len(p) == 3 and _is_int(p[1]) and _is_int(p[2]) and 0 <= p[2] < len(_GOLD_COMPARISONS):
            return f"if gold {_GOLD_COMPARISONS[p[2]]} {p[1]}"
    elif kind == 8:                                         # [8, item]
        if len(p) == 2 and _is_int(p[1]) and p[1] >= 0:
            return f"if has item {p[1]}"
    return None


def _unsay_111(line: str):
    m = _IF_SWITCH.match(line)
    if m:
        return 111, [0, int(m.group(1)), 0 if m.group(2) == "ON" else 1], line[m.end():]
    m = _IF_VARIABLE.match(line)
    if m:
        variable, comparison = int(m.group(1)), _COMPARISONS.index(m.group(2))
        if m.group(3) is not None:
            return 111, [1, variable, 1, int(m.group(3)), comparison], line[m.end():]
        return 111, [1, variable, 0, int(m.group(4)), comparison], line[m.end():]
    if line.startswith("if script "):
        try:
            text, used = _DECODER.raw_decode(line, len("if script "))
        except ValueError:
            return None
        return (111, [12, text], line[used:]) if type(text) is str else None
    try:
        if line.startswith("if self switch "):
            s = _Scan(line).literal("if self switch ")
            name = s.json(str)
            on = s.literal(" is ").value({0: "ON", 1: "OFF"})
            return 111, [2, name, on], s.rest
        if line.startswith("if character "):
            s = _Scan(line).literal("if character ")
            who = s.integer()
            facing = s.literal(" faces ").value(_FACING)
            return 111, [6, who, facing], s.rest
        if line.startswith("if gold "):
            s = _Scan(line).literal("if gold ")
            op = s.value(dict(enumerate(_GOLD_COMPARISONS)))
            amount = s.literal(" ").integer()
            return 111, [7, amount, op], s.rest
        if line.startswith("if button "):
            s = _Scan(line).literal("if button ")
            name = s.json(str)
            return 111, [11, name, s.literal(" is ").value(_BUTTON_STATE)], s.rest
        if line.startswith("if has item "):
            s = _Scan(line).literal("if has item ")
            return 111, [8, s.uint()], s.rest
    except ValueError:
        return None
    return None
