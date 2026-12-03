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
}
_UNSAY: tuple[Callable, ...] = (
    _unsay_101, _unsay_102, _unsay_105, _unsay_111, _unsay_word(112, "loop"), _unsay_word(113, "break loop"),
    _unsay_number(117, "call common event"), _unsay_name(118, "label"), _unsay_name(119, "jump to label"),
    _unsay_121, _unsay_122, _unsay_number(230, "wait"),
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
