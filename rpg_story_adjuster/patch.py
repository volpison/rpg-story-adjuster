"""Change a JSON file's bytes in the smallest way and prove that nothing else changed.

Pure: bytes in, bytes out, no disk. Two kinds of patch:

  * `patch_ints(raw, patches)` replaces the text of the listed integers and nothing else;
  * `patch_lists(raw, patches)` replaces the text of the listed arrays (one page's command list) by the
    compact serialisation of a new list, and nothing else.

Indentation, line endings, key order and every unlisted byte survive exactly. Before it returns, each one
parses the result again and checks, independently of the edit itself, that

  * the new text is valid JSON,
  * every patched path holds its new value, and
  * every other value in the file is unchanged, with the same type (1 is not 1.0 and not true).

Anything wrong raises `PatchError`, and no bytes are returned.
"""
from __future__ import annotations

import json
from typing import Any, NamedTuple, Sequence

from rpg_story_adjuster import fastjson
from rpg_story_adjuster.span import Path, SpanParseError

MAX_INT = 2 ** 53 - 1       # MZ reads numbers as JavaScript numbers; beyond this they stop being exact


class PatchError(Exception):
    """A patch was refused. The text says why, in words for the user."""


class IntPatch(NamedTuple):
    path: Path          # where the number is, e.g. ("events", 1, "pages", 0, "list", 3, "parameters", 0)
    old: int            # what the plan saw there: the patch is refused if the file now says otherwise
    new: int


def patch_ints(raw: bytes, patches: Sequence[IntPatch]) -> bytes:
    """`raw` with each patched integer replaced; every other byte is identical."""
    if not patches:
        return raw
    before, spans = _read(raw, [p.path for p in patches])

    edits: list[tuple[int, int, bytes]] = []
    seen: set = set()
    for p in patches:
        for label, v in (("old", p.old), ("new", p.new)):
            if type(v) is not int:
                raise PatchError(f"Cannot change {_where(p.path)}: the {label} value {v!r} is not a whole number.")
        if abs(p.new) > MAX_INT:
            raise PatchError(f"Cannot change {_where(p.path)}: {p.new} is too large for the game to read exactly.")
        if p.path in seen:
            raise PatchError(f"Cannot change {_where(p.path)} twice in one go.")
        seen.add(p.path)
        span = spans.get(p.path)
        if span is None:
            raise PatchError(f"{_where(p.path)} does not exist in the file (it changed since it was scanned?).")
        if span.kind != "int":
            raise PatchError(f"{_where(p.path)} is not a whole number in the file (it is a {span.kind}).")
        current = int(raw[span.start:span.end])
        if current != p.old:
            raise PatchError(f"{_where(p.path)} is {current}, not {p.old} as when it was scanned: "
                             "the file changed. Scan again.")
        if current != p.new:                                # a patch to the same value keeps its bytes ("-0" stays "-0")
            edits.append((span.start, span.end, str(p.new).encode("ascii")))
    if not edits:
        return raw

    out = bytearray(raw)
    for start, end, text in sorted(edits, reverse=True):    # from the end, so earlier ranges stay valid
        out[start:end] = text
    patched = bytes(out)

    _prove(patched, before, {p.path: p.new for p in patches})
    return patched


class ListPatch(NamedTuple):
    path: Path          # where the array is, e.g. ("events", 1, "pages", 0, "list")
    old: list           # the list the plan saw there: the patch is refused if the file now says otherwise
    new: list           # the list that replaces it


def patch_lists(raw: bytes, patches: Sequence[ListPatch]) -> bytes:
    """`raw` with each listed array replaced by the compact serialisation of its new list.

    The compact layout (no spaces, UTF-8 not escaped) is the one MZ writes for a page's list, so the new
    bytes look like the old ones. A patch whose new list equals the old one changes no byte at all."""
    if not patches:
        return raw
    paths = [p.path for p in patches]
    before, text, base = _load(raw)
    for i, a in enumerate(paths):
        for b in paths[i + 1:]:
            if a[:len(b)] == b or b[:len(a)] == a:          # the same place, or one inside the other
                raise PatchError(f"Cannot change {_where(a)} and {_where(b)} in one go: one holds the other.")
    containers = fastjson.locate(text, base, paths)
    edits: list[tuple[int, int, bytes]] = []
    expected: dict = {}
    for p in patches:
        for label, v in (("old", p.old), ("new", p.new)):
            if not isinstance(v, list):
                raise PatchError(f"Cannot replace {_where(p.path)}: the {label} value is not a list.")
        span = containers.get(p.path)
        if span is None or span.kind != "array":
            raise PatchError(f"{_where(p.path)} is not a list in the file (it changed since it was read?).")
        if not same_json(_value_at(before, p.path), p.old):
            raise PatchError(f"The list at {_where(p.path)} is not the one that was read: the file changed. "
                             "Read it again.")
        expected[p.path] = p.new
        try:
            if same_json(p.old, p.new):
                continue                                    # nothing to change: keep every byte as it is
            text = json.dumps(p.new, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
        except RecursionError:                              # a list nested beyond what Python (or the reader) takes
            raise PatchError(f"The new list for {_where(p.path)} is nested too deeply to be written.") from None
        except (TypeError, ValueError) as e:
            raise PatchError(f"The new list for {_where(p.path)} cannot be written as JSON ({e}).") from None
        edits.append((span.start, span.end, text))
    if not edits:
        return raw

    out = bytearray(raw)
    for start, end, text in sorted(edits, reverse=True):
        out[start:end] = text
    patched = bytes(out)

    _prove(patched, before, expected)
    return patched


def _load(raw: bytes):
    try:
        return fastjson.load(raw)
    except SpanParseError as e:
        raise PatchError(f"The file cannot be read as JSON ({e}), so it was not changed.") from None


def _read(raw: bytes, paths):
    """(value, {path: Span}) with the span of the scalar or container at each path that exists."""
    value, text, base = _load(raw)
    spans = fastjson.locate(text, base, paths)
    return value, {path: span for path, span in spans.items() if span.kind not in ("array", "object")}


def _canonical(value: Any) -> str:
    """One string per value, different when the kind differs (1, 1.0, true), the key order differs or any
    value differs: what the proof compares, at the speed of Python's own writer."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=True)


def _prove(patched: bytes, before: Any, new_values: dict) -> None:
    """The patched bytes are valid JSON, every patched path holds its new value and every other value is what
    it was, with the same type. Raises PatchError at the first difference."""
    try:
        after, _, _ = fastjson.load(patched)
    except SpanParseError as e:
        raise PatchError(f"The change would have produced invalid JSON ({e}); nothing was written.") from None
    for path, new in new_values.items():                       # the value read back is the one asked for, in kind too
        if not same_json(_value_at(after, path), new):
            raise PatchError(f"After the change {_where(path)} is {_value_at(after, path)!r}, not {new!r}.")
    expected = before
    for path, new in sorted(new_values.items(), key=lambda item: len(item[0])):
        if not path:
            expected = new
            continue
        parent = expected
        for step in path[:-1]:
            parent = parent[step]
        parent[path[-1]] = new
    try:
        if _canonical(expected) == _canonical(after):
            return
    except (RecursionError, ValueError):
        pass                                                # let the detailed walk below say what differs
    _check_only_patched_changed(expected, after, (), new_values)
    raise PatchError("The change would alter the file somewhere other than the patched values.")


def _value_at(value: Any, path: Path) -> Any:
    for step in path:
        value = value[step]
    return value


def same_json(a: Any, b: Any) -> bool:
    """Equal in value and in kind all the way down (1 is not 1.0 and not true; key order counts)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return list(a) == list(b) and all(same_json(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_json(x, y) for x, y in zip(a, b))
    return a == b


def _where(path: Path) -> str:
    return "the value at " + "/".join(str(step) for step in path) if path else "the top-level value"


def _check_only_patched_changed(before, after, path: Path, new_values: dict) -> None:
    if path in new_values:
        if not same_json(after, new_values[path]):
            raise PatchError(f"After the change {_where(path)} is {after!r}, not {new_values[path]!r}.")
        return
    if type(before) is not type(after):
        raise PatchError(f"The change would alter the kind of value at {_where(path)}.")
    if isinstance(before, dict):
        if list(before) != list(after):
            raise PatchError(f"The change would alter the keys at {_where(path)}.")
        for key in before:
            _check_only_patched_changed(before[key], after[key], path + (key,), new_values)
    elif isinstance(before, list):
        if len(before) != len(after):
            raise PatchError(f"The change would alter the length of the list at {_where(path)}.")
        for i, (b, a) in enumerate(zip(before, after)):
            _check_only_patched_changed(b, a, path + (i,), new_values)
    elif before != after:
        raise PatchError(f"The change would alter {_where(path)}: {before!r} became {after!r}.")
