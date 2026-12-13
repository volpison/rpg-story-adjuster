"""A fast, strict way to read a JSON file and find where a few values sit in it.

`span.parse_with_spans` reads every byte in Python and takes about a second per megabyte; a whole game takes
minutes. The patcher needs far less than a span for every value: the whole file as data (to prove nothing else
changed) and the byte range of the few values it will replace. This module gets both at the speed of Python's own
C reader:

  * `load(raw)` reads the file with the same strictness as `span.parse_with_spans` (duplicate keys, NaN,
    control characters, bad escapes, bad UTF-8, trailing data and nesting deeper than MAX_DEPTH are refused with
    `SpanParseError`) and returns the value and the text;
  * `locate(text, base, paths)` finds the byte range of the value at each path, by decoding past every sibling
    that is not on the way, so the cost is about one read of the part of the file before the last wanted value.

The two readers must agree. `tests/test_fastjson.py` compares them on generated documents, byte for byte.
"""
from __future__ import annotations

import itertools
import json
import re
from typing import Any

from rpg_story_adjuster.span import BOM, MAX_DEPTH, Span, SpanParseError, parse_with_spans

_DECODER = json.JSONDecoder()
_WS = re.compile(r"[ \t\n\r]*")
_STRINGS = re.compile(rb'"(?:[^"\\]|\\.)*"', re.DOTALL)
_BRACKETS_ONLY = bytes(range(256)).translate(None, delete=b"[]{}")      # every byte that is not a bracket
_STEP = tuple(1 if b in b"[{" else -1 if b in b"]}" else 0 for b in range(256))


def _no_duplicates(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        seen: set = set()
        for key, _ in pairs:
            if key in seen:
                raise SpanParseError(f"the key {key!r} appears twice")
            seen.add(key)
    return result


def _refuse_constant(name: str):
    raise SpanParseError(f"unexpected {name}")


def load(raw: bytes) -> tuple[Any, str, int]:
    """(value, text, base): the parsed file, its text without a byte order mark, and the number of bytes that
    mark takes (the byte ranges that `locate` gives count from the first byte of the file)."""
    base = len(BOM) if raw.startswith(BOM) else 0
    try:
        text = raw[base:].decode("utf-8")
    except UnicodeDecodeError as e:
        raise SpanParseError(f"invalid string or byte ({e})") from None
    try:
        value = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_refuse_constant)
    except SpanParseError:
        raise
    except RecursionError:
        raise SpanParseError("nesting too deep") from None
    except ValueError as e:                                    # bad syntax, a control character, a bad escape ...
        raise SpanParseError(str(e)) from None
    depth = _depth(raw[base:])
    if depth > MAX_DEPTH:
        raise SpanParseError(f"nesting deeper than {MAX_DEPTH} levels")
    if depth == MAX_DEPTH:                                     # the boundary: the old reader refuses any value
        parse_with_spans(raw)                                  # inside the 64th container, so let it decide
    return value, text, base


def _depth(raw: bytes) -> int:
    """How deeply arrays and objects nest (brackets inside strings do not count)."""
    brackets = _STRINGS.sub(b"", raw).translate(None, delete=_BRACKETS_ONLY)
    return max(itertools.accumulate(map(_STEP.__getitem__, brackets)), default=0)


def locate(text: str, base: int, paths) -> dict:
    """{path: Span} for each path that exists in `text` (a document `load` accepted), with byte ranges as
    `span.parse_with_spans` gives them: an array or object from its opening bracket to one past its closing one;
    a string without its quotes; any other scalar as written. A path that is not in the document is absent."""
    trie: dict = {}
    for path in paths:
        node = trie
        for step in path:
            node = node.setdefault(step, {})
        node[_HERE] = path
    found: dict = {}                                           # path -> (start, end, kind), in characters
    pending = [len(set(paths))]
    pos = _WS.match(text, 0).end()
    _walk(text, pos, trie, found, pending)
    return _to_bytes(text, base, found)


_HERE = object()


def _walk(text: str, pos: int, trie: dict, found: dict, pending: list):
    """`pos` is at a value; `trie` says which paths below are wanted. Returns the end of the value, or None when
    nothing more is wanted anywhere (so there is no need to read on)."""
    if _HERE in trie:
        value, end = _DECODER.raw_decode(text, pos)
        found[trie[_HERE]] = (pos, end, _kind(value), text[pos] == "[" or text[pos] == "{")
        pending[0] -= 1
        if len(trie) == 1:                                     # nothing wanted inside it
            return end if pending[0] else None
    c = text[pos]
    if c == "{":
        return _walk_object(text, pos, trie, found, pending)
    if c == "[":
        return _walk_array(text, pos, trie, found, pending)
    _, end = _DECODER.raw_decode(text, pos)
    return end


def _walk_object(text, pos, trie, found, pending):
    pos = _WS.match(text, pos + 1).end()
    if text[pos] == "}":
        return pos + 1 if pending[0] else None
    while True:
        key, pos = _DECODER.raw_decode(text, pos)
        pos = _WS.match(text, _WS.match(text, pos).end() + 1).end()      # past the colon
        sub = trie.get(key)
        if sub is not None:
            pos = _walk(text, pos, sub, found, pending)
            if pos is None:
                return None
        else:
            _, pos = _DECODER.raw_decode(text, pos)
        pos = _WS.match(text, pos).end()
        if text[pos] == "}":
            return pos + 1 if pending[0] else None
        pos = _WS.match(text, pos + 1).end()                   # past the comma


def _walk_array(text, pos, trie, found, pending):
    pos = _WS.match(text, pos + 1).end()
    if text[pos] == "]":
        return pos + 1 if pending[0] else None
    index = 0
    while True:
        sub = trie.get(index)
        if sub is not None:
            pos = _walk(text, pos, sub, found, pending)
            if pos is None:
                return None
        else:
            _, pos = _DECODER.raw_decode(text, pos)
        index += 1
        pos = _WS.match(text, pos).end()
        if text[pos] == "]":
            return pos + 1 if pending[0] else None
        pos = _WS.match(text, pos + 1).end()


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if value is None:
        return "null"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def _to_bytes(text: str, base: int, found: dict) -> dict:
    """Turn character positions into byte positions (one pass over the text, from the first needed position)."""
    if text.isascii():
        scale = lambda i: base + i                             # noqa: E731
    else:
        wanted = sorted({i for start, end, _, _ in found.values() for i in (start, end)})
        table: dict = {}
        chars, size = 0, base
        for i in wanted:
            size += len(text[chars:i].encode("utf-8"))
            chars = i
            table[i] = size
        scale = table.__getitem__
    out = {}
    for path, (start, end, kind, _) in found.items():
        if kind == "string":
            out[path] = Span(scale(start) + 1, scale(end) - 1, "string")
        else:
            out[path] = Span(scale(start), scale(end), kind)
    return out
