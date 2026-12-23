"""Show Text (101), Show Choices (102) and Select Item (105): the face, background and position words."""
from __future__ import annotations

import re

from rpg_story_adjuster.forms.common import _INT, _is_int
from rpg_story_adjuster.forms.scan import _BOOLS, _Scan, _word
from rpg_story_adjuster.textjson import dumps


_BACKGROUND = {0: "window", 1: "dim", 2: "transparent"}


_TEXT_POSITION = {0: "top", 1: "middle", 2: "bottom"}


_CHOICE_POSITION = {0: "left", 1: "middle", 2: "right"}


_CANCEL = {-1: "disallow", -2: "branch"}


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


def _say_105(p):
    if isinstance(p, list) and len(p) == 2 and _is_int(p[0]) and type(p[1]) is bool:
        return f"show scrolling text speed={p[0]} no_fast={'true' if p[1] else 'false'}"
    return None


def _unsay_105(line: str):
    m = re.match(rf"show scrolling text speed={_INT} no_fast=(true|false)", line)
    return (105, [int(m.group(1)), _BOOLS[m.group(2)]], line[m.end():]) if m else None
