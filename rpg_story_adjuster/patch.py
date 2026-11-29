"""Change whole numbers in a JSON file's bytes and prove that nothing else changed.

Pure: bytes in, bytes out, no disk. `patch_ints(raw, patches)` replaces the text of the listed integers and
nothing else, so indentation, line endings, key order and every unlisted byte survive exactly. Before it
returns, it parses the result again and checks, independently of the edit itself, that

  * the new text is valid JSON,
  * every patched path holds its new value, and
  * every other value in the file is unchanged, with the same type (1 is not 1.0 and not true).

Anything wrong raises `PatchError`, and no bytes are returned.
"""
from __future__ import annotations

from typing import NamedTuple, Sequence

from rpg_story_adjuster.span import Path, SpanParseError, parse_with_spans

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
    try:
        before, spans = parse_with_spans(raw)
    except SpanParseError as e:
        raise PatchError(f"The file cannot be read as JSON ({e}), so it was not changed.") from None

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

    try:
        after, _ = parse_with_spans(patched)
    except SpanParseError as e:
        raise PatchError(f"The change would have produced invalid JSON ({e}); nothing was written.") from None
    _check_only_patched_changed(before, after, (), {p.path: p.new for p in patches})
    return patched


def _where(path: Path) -> str:
    return "the value at " + "/".join(str(step) for step in path) if path else "the top-level value"


def _check_only_patched_changed(before, after, path: Path, new_values: dict) -> None:
    if path in new_values:
        if type(after) is not int or after != new_values[path]:
            raise PatchError(f"After the change {_where(path)} is {after!r}, not {new_values[path]}.")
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
