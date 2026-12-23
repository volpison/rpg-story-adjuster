"""Comment and Script heads, and the table that `say` and `unsay` go through."""
from __future__ import annotations

from typing import Callable

from rpg_story_adjuster.forms.changes import _say_change, _unsay_change
from rpg_story_adjuster.forms.conditions import _say_111, _unsay_111
from rpg_story_adjuster.forms.declared import _FORM_PAIRS
from rpg_story_adjuster.forms.messages import _say_101, _say_102, _say_105, _unsay_101, _unsay_102, _unsay_105
from rpg_story_adjuster.forms.simple import (
    _say_301, _say_name, _say_no_parameters, _say_number, _unsay_301, _unsay_name, _unsay_number, _unsay_word)
from rpg_story_adjuster.forms.state import _say_121, _say_122, _say_123, _unsay_121, _unsay_122, _unsay_123
from rpg_story_adjuster.patch import same_json


TEXT_HEADS = {108: "comment", 355: "script"}


def unsay_text_head(line: str):
    """`(code, rest)` for a line that is just `comment` or `script` (and maybe extras), else None."""
    for code, word in TEXT_HEADS.items():
        if line == word or line.startswith(word + " @"):
            return code, line[len(word):]
    return None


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
