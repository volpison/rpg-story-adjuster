"""JSON as the readable text writes it. Pure.

One line, always valid UTF-8, accents as they are."""

from __future__ import annotations

import json
import re

_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"the key {key!r} is written twice")
        out[key] = value
    return out


def _no_constant(name):
    raise ValueError(f"{name} is not JSON; a number has to be a number")


def _finite(text):
    value = float(text)
    if value in (float("inf"), float("-inf")):
        raise ValueError(f"{text} is too large for a number")
    return value


# The reader of the text: no repeated keys, no NaN or Infinity, no number too large to be a number. What it
# reads is always something `dumps` can write again.
STRICT = json.JSONDecoder(object_pairs_hook=_no_duplicates, parse_constant=_no_constant, parse_float=_finite)


def dumps(value, compact: bool = False) -> str:
    """JSON for one value: accents as they are, never a raw line break (U+2028, U+2029 and U+0085 are
    escaped), and escaped as `\\uXXXX` wherever UTF-8 could not hold the character (a lone surrogate)."""
    kwargs = {"separators": (",", ":")} if compact else {"separators": (", ", ": ")}
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, **kwargs)
    if _LONE_SURROGATE.search(text):
        text = json.dumps(value, ensure_ascii=True, allow_nan=False, **kwargs)
    return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\u0085", "\\u0085")
