"""The friendly words for single commands, in both directions. Pure.

`say(code, params)` returns the line for a command, or None when no friendly form says exactly what the
parameters say. It checks itself: a line is returned only if `unsay` reads it back to the very same
parameters (same values, same JSON types). `unsay(line)` is the same table read the other way; the parser
of phase 5 uses it, so the printer and the parser cannot disagree.

A line may be followed by ` @{...}` (the command's extra keys), which the caller handles; `unsay` returns
what is left after the command, and the caller accepts only "" or text starting with " @".
"""

from __future__ import annotations

import json
import re
from typing import Callable

from .patch import same_json
from .textjson import dumps

_DECODER = json.JSONDecoder()

_NUMBER = r"(0|[1-9][0-9]*)"
_INT = r"(0|-?[1-9][0-9]*)"
_OPS = ("=", "+=", "-=", "*=", "/=", "%=")


def _is_int(v) -> bool:
    return type(v) is int


def _range(start: int, end: int) -> str:
    return str(start) if start == end else f"{start}..{end}"


# --------------------------------------------------------------------------------------------
# Control Switches (121): [start, end, 0 ON | 1 OFF]
# --------------------------------------------------------------------------------------------

_SWITCH = re.compile(rf"set switch {_NUMBER}(?:\.\.{_NUMBER})? = (ON|OFF)")


def _say_121(p):
    if not (isinstance(p, list) and len(p) == 3 and all(_is_int(v) for v in p)):
        return None
    start, end, value = p
    if not (0 <= start <= end and value in (0, 1)):
        return None
    return f"set switch {_range(start, end)} = {'ON' if value == 0 else 'OFF'}"


def _unsay_121(line: str):
    m = _SWITCH.match(line)
    if not m:
        return None
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) is not None else start
    return 121, [start, end, 0 if m.group(3) == "ON" else 1], line[m.end():]


# --------------------------------------------------------------------------------------------
# Control Variables (122): [start, end, operation, operandType, operand ...]
#   type 0 constant [v] | 1 variable [id] | 2 random [min, max] | 3 game data [type, p1, p2] | 4 script [text]
# --------------------------------------------------------------------------------------------

_VARIABLE = re.compile(rf"set variable {_NUMBER}(?:\.\.{_NUMBER})? (=|\+=|-=|\*=|/=|%=) ")
_OPERAND_SHAPES = {0: 1, 1: 1, 2: 2, 3: 3, 4: 1}     # operand type -> how many parameters follow the type


def _say_122(p):
    if not (isinstance(p, list) and len(p) >= 5 and all(_is_int(v) for v in p[:4])):
        return None
    start, end, op, kind = p[:4]
    operand = p[4:]
    if not (0 <= start <= end and 0 <= op < len(_OPS) and _OPERAND_SHAPES.get(kind) == len(operand)):
        return None
    if kind == 4:
        if type(operand[0]) is not str:
            return None
        text = "script " + dumps(operand[0])
    elif not all(_is_int(v) for v in operand):
        return None
    elif kind == 0:
        text = str(operand[0])
    elif kind == 1:
        if operand[0] < 0:
            return None
        text = f"variable {operand[0]}"
    elif kind == 2:
        text = f"random {operand[0]}..{operand[1]}"
    else:
        text = f"game data type={operand[0]} param1={operand[1]} param2={operand[2]}"
    return f"set variable {_range(start, end)} {_OPS[op]} {text}"


_RANDOM = re.compile(rf"random {_INT}\.\.{_INT}")
_GAME_DATA = re.compile(rf"game data type={_INT} param1={_INT} param2={_INT}")
_CONSTANT = re.compile(_INT)
_VARIABLE_OPERAND = re.compile(rf"variable {_NUMBER}")


def _unsay_122(line: str):
    m = _VARIABLE.match(line)
    if not m:
        return None
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) is not None else start
    head = [start, end, _OPS.index(m.group(3))]
    rest = line[m.end():]
    if rest.startswith("script "):
        try:
            text, used = _DECODER.raw_decode(rest, len("script "))
        except ValueError:
            return None
        return (122, head + [4, text], rest[used:]) if type(text) is str else None
    for kind, pattern in ((1, _VARIABLE_OPERAND), (2, _RANDOM), (3, _GAME_DATA)):
        m = pattern.match(rest)
        if m:
            return 122, head + [kind] + [int(g) for g in m.groups()], rest[m.end():]
    m = _CONSTANT.match(rest)
    if m:
        return 122, head + [0, int(m.group(0))], rest[m.end():]
    return None


# --------------------------------------------------------------------------------------------
# Conditional Branch (111), the kinds with words so far:
#   [0, switch, 0 ON | 1 OFF] | [1, variable, 0 constant | 1 variable, operand, comparison] | [12, script]
# The line is the opener of the block; the block's words are the printer's.
# --------------------------------------------------------------------------------------------

_COMPARISONS = ("==", ">=", "<=", ">", "<", "!=")
_IF_SWITCH = re.compile(rf"if switch {_NUMBER} is (ON|OFF)")
_IF_VARIABLE = re.compile(rf"if variable {_NUMBER} (==|>=|<=|!=|>|<) (?:variable {_NUMBER}|{_INT})")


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
    return None


# --------------------------------------------------------------------------------------------
# The table
# --------------------------------------------------------------------------------------------

_SAY: dict[int, Callable] = {111: _say_111, 121: _say_121, 122: _say_122}
_UNSAY: tuple[Callable, ...] = (_unsay_111, _unsay_121, _unsay_122)


def say(code: int, params) -> str | None:
    """The friendly line for one command, only if it reads back exactly."""
    function = _SAY.get(code)
    if function is None:
        return None
    try:
        line = function(params)
    except (TypeError, IndexError, ValueError):
        return None
    if line is None:
        return None
    read = unsay(line)
    if read is None or read[0] != code or read[2] != "" or not same_json(read[1], params):
        return None
    return line


def unsay(line: str):
    """`(code, parameters, rest)` for a line that starts with a friendly form, else None. `rest` is what
    follows the command on the line: "" or the ` @{...}` extras, which the caller reads."""
    for function in _UNSAY:
        found = function(line)
        if found is not None:
            return found
    return None
