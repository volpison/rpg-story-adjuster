"""Control Switches (121), Control Variables (122) and Control Self Switch (123)."""
from __future__ import annotations

import re

from rpg_story_adjuster.forms.common import _DECODER, _INT, _NUMBER, _ON_OFF, _OPS, _is_int, _range
from rpg_story_adjuster.forms.scan import _Scan
from rpg_story_adjuster.textjson import dumps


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


def _say_123(p):
    if isinstance(p, list) and len(p) == 2 and type(p[0]) is str and _is_int(p[1]) and p[1] in (0, 1):
        return f"set self switch {dumps(p[0])} = {_ON_OFF[p[1]]}"
    return None


def _unsay_123(line: str):
    if not line.startswith("set self switch "):
        return None
    try:
        s = _Scan(line).literal("set self switch ")
        name = s.json(str)
        value = s.literal(" = ").value(_ON_OFF)
    except ValueError:
        return None
    return 123, [name, value], s.rest
