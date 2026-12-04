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


# --------------------------------------------------------------------------------------------
# Show Text (101): [face, faceIndex, background, position, speaker]; its text lines are the printer's
# Show Choices (102): [choices, cancelType, defaultType, position, background]; the answers are the printer's
# Named values: the editor's words; a number that has no word is written as the number.
# --------------------------------------------------------------------------------------------

_BACKGROUND = {0: "window", 1: "dim", 2: "transparent"}
_TEXT_POSITION = {0: "top", 1: "middle", 2: "bottom"}
_CHOICE_POSITION = {0: "left", 1: "middle", 2: "right"}
_CANCEL = {-1: "disallow", -2: "branch"}


def _word(words: dict, value: int) -> str:
    return words.get(value, str(value))


class _Scan:
    """Reads a line from left to right; any mismatch raises ValueError (a line that is not a form)."""

    def __init__(self, line: str, pos: int = 0):
        self.line, self.pos = line, pos

    def literal(self, text: str):
        if not self.line.startswith(text, self.pos):
            raise ValueError(text)
        self.pos += len(text)
        return self

    def json(self, kind: type):
        try:
            value, self.pos = _DECODER.raw_decode(self.line, self.pos)
        except ValueError:
            raise ValueError("json") from None
        if type(value) is not kind:
            raise ValueError("json kind")
        return value

    def value(self, words: dict) -> int:
        """A word of the table, or a whole number."""
        by_word = {w: n for n, w in words.items()}
        for word in sorted(by_word, key=len, reverse=True):
            if self.line.startswith(word, self.pos) and not self._word_char(self.pos + len(word)):
                self.pos += len(word)
                return by_word[word]
        m = re.compile(_INT).match(self.line, self.pos)
        if not m or self._word_char(m.end()):
            raise ValueError("value")
        self.pos = m.end()
        return int(m.group(0))

    def integer(self) -> int:
        return self.value({})

    def uint(self) -> int:
        m = re.compile(_NUMBER).match(self.line, self.pos)
        if not m or self._word_char(m.end()):
            raise ValueError("number")
        self.pos = m.end()
        return int(m.group(0))

    def boolean(self) -> bool:
        for word, value in _BOOLS.items():
            if self.line.startswith(word, self.pos) and not self._word_char(self.pos + len(word)):
                self.pos += len(word)
                return value
        raise ValueError("bool")

    def _word_char(self, i: int) -> bool:
        return i < len(self.line) and (self.line[i].isalnum() or self.line[i] in "-_")

    @property
    def rest(self) -> str:
        return self.line[self.pos:]


def _say_101(p):
    if not (isinstance(p, list) and len(p) == 5 and type(p[0]) is str and all(_is_int(v) for v in p[1:4])
            and type(p[4]) is str):
        return None
    face, index, background, position, speaker = p
    return (f"show text face={dumps(face)} index={index} background={_word(_BACKGROUND, background)} "
            f"position={_word(_TEXT_POSITION, position)} speaker={dumps(speaker)}")


def _unsay_101(line: str):
    if not line.startswith("show text face="):
        return None
    try:
        s = _Scan(line).literal("show text face=")
        face = s.json(str)
        index = s.literal(" index=").integer()
        background = s.literal(" background=").value(_BACKGROUND)
        position = s.literal(" position=").value(_TEXT_POSITION)
        speaker = s.literal(" speaker=").json(str)
    except ValueError:
        return None
    return 101, [face, index, background, position, speaker], s.rest


def _say_102(p):
    if not (isinstance(p, list) and len(p) == 5 and isinstance(p[0], list) and all(type(c) is str for c in p[0])
            and all(_is_int(v) for v in p[1:])):
        return None
    choices, cancel, default, position, background = p
    return (f"show choices {dumps(choices)} cancel={_word(_CANCEL, cancel)} default={default} "
            f"position={_word(_CHOICE_POSITION, position)} background={_word(_BACKGROUND, background)}")


def _unsay_102(line: str):
    if not line.startswith("show choices "):
        return None
    try:
        s = _Scan(line).literal("show choices ")
        choices = s.json(list)
        if not all(type(c) is str for c in choices):
            return None
        cancel = s.literal(" cancel=").value(_CANCEL)
        default = s.literal(" default=").integer()
        position = s.literal(" position=").value(_CHOICE_POSITION)
        background = s.literal(" background=").value(_BACKGROUND)
    except ValueError:
        return None
    return 102, [choices, cancel, default, position, background], s.rest


# --------------------------------------------------------------------------------------------
# Show Scrolling Text (105): [speed, noFast]; its text lines are the printer's
# --------------------------------------------------------------------------------------------

_BOOLS = {"true": True, "false": False}


def _say_105(p):
    if isinstance(p, list) and len(p) == 2 and _is_int(p[0]) and type(p[1]) is bool:
        return f"show scrolling text speed={p[0]} no_fast={'true' if p[1] else 'false'}"
    return None


def _unsay_105(line: str):
    m = re.match(rf"show scrolling text speed={_INT} no_fast=(true|false)", line)
    return (105, [int(m.group(1)), _BOOLS[m.group(2)]], line[m.end():]) if m else None


# --------------------------------------------------------------------------------------------
# Forms declared as a list of fields: one declaration gives both directions.
#   ("uint" | "int" | "str" | "bool" | "obj" | "audio" | words-dict | "zero", name or None)
# A field with a name is written `name=value`, one without is written as its value, "zero" is a parameter
# that must be the number 0 and is not written. "audio" is a sound object (name, volume, pitch, pan).
# --------------------------------------------------------------------------------------------

_AUDIO_KEYS = ("name", "volume", "pitch", "pan")


def _field_ok(kind, value) -> bool:
    if kind == "uint":
        return _is_int(value) and value >= 0
    if kind == "int":
        return _is_int(value)
    if kind == "str":
        return type(value) is str
    if kind == "bool":
        return type(value) is bool
    if kind == "obj":
        return type(value) is dict
    if kind == "zero":
        return _is_int(value) and value == 0
    if kind == "color":
        return type(value) is list and len(value) == 4 and all(_is_int(v) for v in value)
    if kind == "audio":
        return (type(value) is dict and list(value) == list(_AUDIO_KEYS) and type(value["name"]) is str
                and all(_is_int(value[k]) for k in _AUDIO_KEYS[1:]))
    return _is_int(value)                                   # a words table: the word, or the number


def _field_text(kind, value) -> str:
    if kind in ("uint", "int"):
        return str(value)
    if kind == "str":
        return dumps(value)
    if kind == "bool":
        return "true" if value else "false"
    if kind == "obj":
        return dumps(value, compact=True)
    if kind == "color":
        return dumps(value)
    if kind == "audio":
        return f"{dumps(value['name'])} volume={value['volume']} pitch={value['pitch']} pan={value['pan']}"
    return _word(kind, value)


def _field_read(kind, s: "_Scan"):
    if kind == "uint":
        return s.uint()
    if kind == "int":
        return s.integer()
    if kind == "str":
        return s.json(str)
    if kind == "bool":
        return s.boolean()
    if kind == "obj":
        return s.json(dict)
    if kind == "color":
        value = s.json(list)
        if not _field_ok("color", value):
            raise ValueError("color")
        return value
    if kind == "audio":
        name = s.json(str)
        volume = s.literal(" volume=").integer()
        pitch = s.literal(" pitch=").integer()
        pan = s.literal(" pan=").integer()
        return {"name": name, "volume": volume, "pitch": pitch, "pan": pan}
    return s.value(kind)


def _form(code: int, prefix: str, fields: tuple):
    """`(say, unsay)` for a command written as `prefix` followed by its fields."""
    def say(p):
        if not (isinstance(p, list) and len(p) == len(fields)
                and all(_field_ok(kind, v) for (kind, _), v in zip(fields, p))):
            return None
        parts = [prefix]
        for (kind, name), value in zip(fields, p):
            if kind == "zero":
                continue
            parts.append((name + "=" if name else "") + _field_text(kind, value))
        return " ".join(parts)

    def unsay(line: str):
        if not line.startswith(prefix + " "):
            return None
        try:
            s = _Scan(line).literal(prefix)
            params = []
            for kind, name in fields:
                if kind == "zero":
                    params.append(0)
                    continue
                s.literal(" ")
                if name:
                    s.literal(name + "=")
                params.append(_field_read(kind, s))
        except ValueError:
            return None
        return code, params, s.rest

    return say, unsay


_ORIGIN = {0: "upper_left", 1: "center"}
_DESIGNATION = {0: "direct", 1: "variables"}
_BLEND = {0: "normal", 1: "additive", 2: "multiply", 3: "screen"}
_EASING = {0: "constant_speed", 1: "slow_start", 2: "slow_end", 3: "slow_start_and_end"}
_PICTURE_AT = (("int", "x"), ("int", "y"), ("int", "scale_x"), ("int", "scale_y"), ("int", "opacity"))

_DIRECTION = {0: "retain", 2: "down", 4: "left", 6: "right", 8: "up"}
_FADE = {0: "black", 1: "white", 2: "none"}

_ON_OFF = {0: "ON", 1: "OFF"}
_ENABLE = {0: "enable", 1: "disable"}
_ITEM_TYPE = {1: "regular_item", 2: "key_item", 3: "hidden_item_a", 4: "hidden_item_b"}
_SCROLL = {2: "down", 4: "left", 6: "right", 8: "up"}
_PARTY = {0: "add", 1: "remove"}

_FORMS = {
    103: ("input number", (("uint", "variable"), ("uint", "digits"))),
    104: ("select item", (("uint", "variable"), (_ITEM_TYPE, "type"))),
    129: ("change party member", (("uint", "actor"), (_PARTY, "operation"), ("bool", "initialize"))),
    134: ("change save access", ((_ENABLE, None),)),
    135: ("change menu access", ((_ENABLE, None),)),
    136: ("change encounter", ((_ENABLE, None),)),
    137: ("change formation access", ((_ENABLE, None),)),
    203: ("set event location", (("int", "character"), ({0: "direct", 1: "variables", 2: "exchange"}, "designation"),
                                 ("int", "x"), ("int", "y"), (_DIRECTION, "direction"))),
    204: ("scroll map", ((_SCROLL, "direction"), ("uint", "distance"), ("uint", "speed"), ("bool", "wait"))),
    211: ("change transparency", ((_ON_OFF, None),)),
    233: ("rotate picture", (("uint", None), ("int", "speed"))),
    283: ("change battle background", (("str", "floor"), ("str", "wall"))),
    303: ("name input", (("uint", "actor"), ("uint", "max"))),
    320: ("change name", (("uint", "actor"), ("str", "name"))),
    322: ("change actor images", (("uint", "actor"), ("str", "character"), ("uint", "character_index"), ("str", "face"),
                                  ("uint", "face_index"), ("str", "battler"))),
    201: ("transfer player", ((_DESIGNATION, "designation"), ("int", "map"), ("int", "x"), ("int", "y"),
                              (_DIRECTION, "direction"), (_FADE, "fade"))),
    212: ("show animation", (("int", "character"), ("uint", "animation"), ("bool", "wait"))),
    213: ("show balloon", (("int", "character"), ("uint", "balloon"), ("bool", "wait"))),
    223: ("tint screen", (("color", None), ("uint", "duration"), ("bool", "wait"))),
    224: ("flash screen", (("color", None), ("uint", "duration"), ("bool", "wait"))),
    225: ("shake screen", (("int", "power"), ("int", "speed"), ("uint", "duration"), ("bool", "wait"))),
    231: ("show picture", (("uint", None), ("str", None), (_ORIGIN, "origin"), (_DESIGNATION, "designation"))
          + _PICTURE_AT + ((_BLEND, "blend"),)),
    232: ("move picture", (("uint", None), ("zero", None), (_ORIGIN, "origin"), (_DESIGNATION, "designation"))
          + _PICTURE_AT + ((_BLEND, "blend"), ("uint", "duration"), ("bool", "wait"), (_EASING, "easing"))),
    235: ("erase picture", (("uint", None),)),
    241: ("play bgm", (("audio", None),)),
    242: ("fade out bgm", (("uint", None),)),
    245: ("play bgs", (("audio", None),)),
    246: ("fade out bgs", (("uint", None),)),
    249: ("play me", (("audio", None),)),
    250: ("play se", (("audio", None),)),
    357: ("plugin command", (("str", None), ("str", None), ("str", None), ("obj", None))),
}
declare = _form          # for other modules that declare forms the same way (routes)
_FORM_PAIRS = {code: _form(code, prefix, fields) for code, (prefix, fields) in _FORMS.items()}

# --------------------------------------------------------------------------------------------
# Change Gold (125), Items (126), Weapons (127), Armors (128):
#   [op 0 += | 1 -=, 0 constant | 1 variable, operand] with the item's ID in front for 126 to 128
#   and "include equipment" (a boolean) at the end for 127 and 128.
# --------------------------------------------------------------------------------------------

_CHANGE = {125: ("change gold", False, False), 126: ("change items", True, False),
           127: ("change weapons", True, True), 128: ("change armors", True, True)}
_CHANGE_OPS = ("+=", "-=")


def _say_change(code: int):
    prefix, has_id, has_equip = _CHANGE[code]
    size = 3 + has_id + has_equip

    def say(p):
        if not (isinstance(p, list) and len(p) == size):
            return None
        items = list(p)
        equip = items.pop() if has_equip else None
        ident = items.pop(0) if has_id else None
        op, kind, operand = items
        if not (all(_is_int(v) for v in items) and (not has_id or (_is_int(ident) and ident >= 0))
                and (not has_equip or type(equip) is bool) and 0 <= op < len(_CHANGE_OPS)):
            return None
        if kind == 1 and operand < 0:
            return None
        if kind not in (0, 1):
            return None
        parts = [prefix] + ([str(ident)] if has_id else []) + [_CHANGE_OPS[op],
                                                                f"variable {operand}" if kind == 1 else str(operand)]
        if has_equip:
            parts.append("include_equipment=" + ("true" if equip else "false"))
        return " ".join(parts)

    return say


def _unsay_change(code: int):
    prefix, has_id, has_equip = _CHANGE[code]

    def unsay(line: str):
        if not line.startswith(prefix + " "):
            return None
        try:
            s = _Scan(line).literal(prefix + " ")
            ident = [s.uint()] if has_id else []
            if has_id:
                s.literal(" ")
            op = s.value(dict(enumerate(_CHANGE_OPS)))
            s.literal(" ")
            if line.startswith("variable ", s.pos):
                kind, operand = 1, s.literal("variable ").uint()
            else:
                kind, operand = 0, s.integer()
            tail = [s.literal(" include_equipment=").boolean()] if has_equip else []
        except ValueError:
            return None
        return code, ident + [op, kind, operand] + tail, s.rest

    return unsay


# --------------------------------------------------------------------------------------------
# Battle Processing (301): [0 troop | 1 troop in a variable | 2 as a random encounter, id, can escape, can lose]
# --------------------------------------------------------------------------------------------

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


# --------------------------------------------------------------------------------------------
# Change Self Switch (123): ["A".."D", 0 ON | 1 OFF]; Change Transparency (211): [0 ON | 1 OFF]
# --------------------------------------------------------------------------------------------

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


# --------------------------------------------------------------------------------------------
# Loop, Break Loop, Label, Jump to Label, Common Event, Wait
# --------------------------------------------------------------------------------------------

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


# --------------------------------------------------------------------------------------------
# Comment (108) and Script (355): the first line of text is in the command itself, the rest are
# continuation lines (408, 655). The printer writes the word, then every line as a |text| line.
# --------------------------------------------------------------------------------------------

TEXT_HEADS = {108: "comment", 355: "script"}


def unsay_text_head(line: str):
    """`(code, rest)` for a line that is just `comment` or `script` (and maybe extras), else None."""
    for code, word in TEXT_HEADS.items():
        if line == word or line.startswith(word + " @"):
            return code, line[len(word):]
    return None


# --------------------------------------------------------------------------------------------
# The table
# --------------------------------------------------------------------------------------------

_SAY: dict[int, Callable] = {
    101: _say_101, 102: _say_102, 105: _say_105, 111: _say_111, 112: _say_no_parameters("loop"),
    113: _say_no_parameters("break loop"), 117: _say_number("call common event"), 118: _say_name("label"),
    119: _say_name("jump to label"), 121: _say_121, 122: _say_122, 230: _say_number("wait"),
    115: _say_no_parameters("exit event processing"), 214: _say_no_parameters("erase event"),
    221: _say_no_parameters("fade out screen"), 222: _say_no_parameters("fade in screen"),
    123: _say_123, 125: _say_change(125), 126: _say_change(126), 127: _say_change(127), 128: _say_change(128),
    301: _say_301,
    352: _say_no_parameters("open save screen"), 353: _say_no_parameters("game over"),
    354: _say_no_parameters("return to title"),
    243: _say_no_parameters("save bgm"), 244: _say_no_parameters("replay bgm"), 251: _say_no_parameters("stop se"),
    **{code: pair[0] for code, pair in _FORM_PAIRS.items()},
}
_UNSAY: tuple[Callable, ...] = (
    _unsay_101, _unsay_102, _unsay_105, _unsay_111, _unsay_word(112, "loop"), _unsay_word(113, "break loop"),
    _unsay_number(117, "call common event"), _unsay_name(118, "label"), _unsay_name(119, "jump to label"),
    _unsay_121, _unsay_122, _unsay_number(230, "wait"),
    _unsay_word(115, "exit event processing"), _unsay_word(214, "erase event"),
    _unsay_word(221, "fade out screen"), _unsay_word(222, "fade in screen"),
    _unsay_123, _unsay_change(125), _unsay_change(126), _unsay_change(127), _unsay_change(128), _unsay_301,
    _unsay_word(352, "open save screen"), _unsay_word(353, "game over"), _unsay_word(354, "return to title"),
    _unsay_word(243, "save bgm"), _unsay_word(244, "replay bgm"), _unsay_word(251, "stop se"),
    *(pair[1] for pair in _FORM_PAIRS.values()),
)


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
