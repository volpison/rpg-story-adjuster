"""The friendly words for single commands, in both directions. Pure.

`say(code, params)` returns the line for a command, or None when no friendly form says exactly what the
parameters say. It checks itself: a line is returned only if `unsay` reads it back to the very same
parameters (same values, same JSON types). `unsay(line)` is the same table read the other way; the parser
of phase 5 uses it, so the printer and the parser cannot disagree.

A line may be followed by ` @{...}` (the command's extra keys), which the caller handles; `unsay` returns
what is left after the command, and the caller accepts only "" or text starting with " @".


This is a package: one module per family of commands (`state`, `conditions`, `messages`, `declared`,
`changes`, `simple`), the shared helpers (`common`, `scan`) and `registry`, which holds the table that `say` and
`unsay` go through. The names below are the ones other modules and the tests reach; the private tables are listed
because `editorwords` reads them (so the words of the editor files cannot drift from the forms).
"""
from __future__ import annotations

from rpg_story_adjuster.forms.changes import _CHANGE  # noqa: F401
from rpg_story_adjuster.forms.common import _ON_OFF  # noqa: F401
from rpg_story_adjuster.forms.conditions import _BUTTON_STATE, _FACING  # noqa: F401
from rpg_story_adjuster.forms.declared import (  # noqa: F401
    declare, _BLEND, _DESIGNATION, _DIRECTION, _EASING, _ENABLE, _FADE, _FORMS, _ITEM_TYPE, _ORIGIN, _PARTY, _SCROLL)
from rpg_story_adjuster.forms.messages import _BACKGROUND, _CANCEL, _CHOICE_POSITION, _TEXT_POSITION  # noqa: F401
from rpg_story_adjuster.forms.registry import TEXT_HEADS, say, unsay, unsay_text_head, _SAY  # noqa: F401

__all__ = ["TEXT_HEADS", "declare", "say", "unsay", "unsay_text_head"]
