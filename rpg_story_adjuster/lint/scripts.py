"""Reading Script lines: the code without comments and strings, erase calls, state writes, started events."""
from __future__ import annotations

import re

from rpg_story_adjuster.lint.codes import SCRIPT, SCRIPT_MORE
from rpg_story_adjuster.model import Record


_NOT_CODE = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`", re.DOTALL)


def _script_text(record: Record) -> str:
    """The code of a Script line, without comments and without the inside of strings (a call that is written in
    a comment or in a text is not executed)."""
    if record.code in (SCRIPT, SCRIPT_MORE) and record.params and isinstance(record.params[0], str):
        return _NOT_CODE.sub(" ", record.params[0])
    return ""


_ERASE_CALL = re.compile(r"erasePicture\s*\(\s*([^)]*?)\s*\)")


_WRITTEN_NUMBER = re.compile(r"[0-9]{1,9}")              # ASCII digits, a sane length: "²" fails int(), and so does


def _script_erases(record: Record) -> set:
    """The picture numbers a script line erases by a number written in it (`$gameScreen.erasePicture(3)`)."""
    text = _script_text(record)
    return {int(m.group(1)) for m in _ERASE_CALL.finditer(text) if _WRITTEN_NUMBER.fullmatch(m.group(1))}


def _writes_state(record: Record) -> bool:
    """A script line that writes a switch, a variable or a self switch, or erases an event."""
    return bool(_STATE_SCRIPT.search(_script_text(record)))


_START_EVENT = re.compile(r"\$gameMap\.event\(\s*0*([0-9]{1,9})\s*\)\.start\s*\(")   # starts another event of the map


_STATE_SCRIPT = re.compile(r"\.setValue\s*\(|\.erase\s*\(|\.eraseEvent\s*\(|\$gameMap\.erase"
                           r"|\$game(Switches|Variables|SelfSwitches)\._data", re.IGNORECASE)   # writes, not reads
