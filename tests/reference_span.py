"""A JSON reader that remembers where every value sits in the file.

Pure: bytes in, data out. `parse_with_spans(raw)` returns the value (the same one `json.loads` gives) and,
for every scalar, a `Span` with the byte range of its text (and, on request, of every object and array). The
patcher (patch.py) uses the ranges to change a number, or replace one list, without touching any other byte of
the file.

Strict on purpose: a file this reader does not fully understand is refused with `SpanParseError`, so nothing is
ever patched from a guess. Refused: duplicate keys (a path would be ambiguous), control characters and bad
escapes in strings, numbers JSON does not allow, trailing bytes, and nesting deeper than MAX_DEPTH.
A leading UTF-8 byte order mark is accepted; the ranges still count from the first byte of the file.
"""
from __future__ import annotations

import json
import re
from typing import Any, NamedTuple

BOM = b"\xef\xbb\xbf"
MAX_DEPTH = 64          # MZ data nests about a dozen levels; this only stops runaway input

_NUMBER = re.compile(rb"-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?")
_WHITESPACE = b" \t\n\r"
_LITERALS = {b"true": True, b"false": False, b"null": None}


class SpanParseError(ValueError):
    """The bytes are not JSON this reader accepts. The text says where."""


class Span(NamedTuple):
    start: int      # first byte of the value's text (for a string: the first byte after the opening quote)
    end: int        # one past the last byte (for a string: the closing quote's position)
    kind: str       # "int", "float", "string", "bool" or "null"


Path = tuple        # of str (object keys) and int (array positions)


def parse_with_spans(raw: bytes, containers: dict | None = None) -> tuple[Any, dict[Path, Span]]:
    """Parse `raw`. Returns (value, {path: Span}) with one entry per scalar.

    If a dict is passed as `containers`, it is filled with one entry per object and array too: the Span of
    `{...}` or `[...]` (start is the opening bracket, end is one past the closing one, kind "object" or
    "array"). That is what lets a whole command list be replaced (patch.py, `ListPatch`)."""
    spans: dict[Path, Span] = {}
    pos = len(BOM) if raw.startswith(BOM) else 0

    def fail(message: str, at: int) -> SpanParseError:
        return SpanParseError(f"{message} at byte {at}")

    def skip_ws() -> None:
        nonlocal pos
        while pos < len(raw) and raw[pos] in _WHITESPACE:
            pos += 1

    def peek() -> bytes:
        return raw[pos:pos + 1]

    def read_string() -> tuple[str, int]:
        """A string at `pos`: returns (its value, position of the opening quote)."""
        nonlocal pos
        opening = pos
        if peek() != b'"':
            raise fail("expected a string", pos)
        pos += 1
        while pos < len(raw):
            c = raw[pos]
            if c == 0x22:                                   # closing quote
                pos += 1
                try:
                    return json.loads(raw[opening:pos].decode("utf-8")), opening
                except ValueError as e:                     # bad escape, control character, bad UTF-8
                    raise fail(f"invalid string ({e})", opening) from None
            pos += 2 if c == 0x5C else 1                    # a backslash takes the next byte with it
        raise fail("unterminated string", opening)

    def read_value(path: Path, depth: int) -> Any:
        nonlocal pos
        if depth >= MAX_DEPTH:
            raise fail(f"nesting deeper than {MAX_DEPTH} levels", pos)
        skip_ws()
        start = pos
        c = peek()

        if c == b"{":
            pos += 1
            result: dict = {}
            skip_ws()
            if peek() == b"}":
                pos += 1
                if containers is not None:
                    containers[path] = Span(start, pos, "object")
                return result
            while True:
                skip_ws()
                key, key_at = read_string()
                if key in result:
                    raise fail(f"the key {key!r} appears twice", key_at)
                skip_ws()
                if peek() != b":":
                    raise fail("expected ':'", pos)
                pos += 1
                result[key] = read_value(path + (key,), depth + 1)
                skip_ws()
                sep = peek()
                pos += 1
                if sep == b"}":
                    if containers is not None:
                        containers[path] = Span(start, pos, "object")
                    return result
                if sep != b",":
                    raise fail("expected ',' or '}'", pos - 1)

        if c == b"[":
            pos += 1
            items: list = []
            skip_ws()
            if peek() == b"]":
                pos += 1
                if containers is not None:
                    containers[path] = Span(start, pos, "array")
                return items
            while True:
                items.append(read_value(path + (len(items),), depth + 1))
                skip_ws()
                sep = peek()
                pos += 1
                if sep == b"]":
                    if containers is not None:
                        containers[path] = Span(start, pos, "array")
                    return items
                if sep != b",":
                    raise fail("expected ',' or ']'", pos - 1)

        if c == b'"':
            value, _ = read_string()
            spans[path] = Span(start + 1, pos - 1, "string")
            return value

        for word, value in _LITERALS.items():
            if raw.startswith(word, pos):
                pos += len(word)
                spans[path] = Span(start, pos, "null" if value is None else "bool")
                return value

        m = _NUMBER.match(raw, pos)
        if not m:
            raise fail("unexpected byte" if c else "unexpected end of file", pos)
        pos = m.end()
        is_int = m.group(1) is None and m.group(2) is None
        spans[path] = Span(start, pos, "int" if is_int else "float")
        if not is_int:
            return float(m.group())
        try:
            return int(m.group())
        except ValueError:                                  # Python refuses integers of more than 4300 digits
            raise fail("a whole number with far too many digits", start) from None

    try:
        value = read_value((), 0)
    except RecursionError:                                  # cannot happen under MAX_DEPTH; kept as a net
        raise SpanParseError("nesting too deep") from None
    skip_ws()
    if pos != len(raw):
        raise fail("unexpected data after the end of the value", pos)
    return value, spans
