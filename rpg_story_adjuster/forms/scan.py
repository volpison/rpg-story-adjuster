"""A cursor over one line of text, used by the forms that read words and values one after the other."""
from __future__ import annotations

import re

from rpg_story_adjuster.forms.common import _DECODER, _INT, _NUMBER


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


_BOOLS = {"true": True, "false": False}
