"""JSON as the readable text writes it. Pure.

One line, always valid UTF-8, accents as they are."""

from __future__ import annotations

import json
import re

_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def dumps(value, compact: bool = False) -> str:
    """JSON for one value: accents as they are, never a raw line break (U+2028, U+2029 and U+0085 are
    escaped), and escaped as `\\uXXXX` wherever UTF-8 could not hold the character (a lone surrogate)."""
    kwargs = {"separators": (",", ":")} if compact else {"separators": (", ", ": ")}
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, **kwargs)
    if _LONE_SURROGATE.search(text):
        text = json.dumps(value, ensure_ascii=True, allow_nan=False, **kwargs)
    return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\u0085", "\\u0085")
