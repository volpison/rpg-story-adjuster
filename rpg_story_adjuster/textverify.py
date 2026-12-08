"""The check after `apply-text` has written: did exactly what the plan said happen, and nothing else? Reads only.

`apply.py` calls `verify_text_result` once every file is written. Any difference raises `CheckFailed`, and
`apply.py` then puts every file back from the backup. The check has four parts, each independent of how the
plan was made (it re-reads the project, it does not trust the plan's own numbers):

  a. **Nothing else changed.** The files in the data folder are the same set as before; every file the plan did
     not change has the checksum it had; every file it changed has exactly the checksum of the bytes written.
  b. **The lists say what the text said.** In each changed file, every changed list now equals the list the text
     had (value, JSON type and key order).
  c. **It prints and reads back.** Each changed file is printed again and the print is parsed again: it must be
     accepted, and every changed list read from it must equal the text's list. (This is gate R3 on the file as it
     now is: what was written is something the tool itself can show and read.)
  d. **No new read problems.** The project reads with no problem that it did not have before.

`capture` takes the "before" state under the lock, right before the first write.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .parser import ParseError, parse_text
from .patch import same_json
from .printer import print_file
from .project import ProjectError, read_snapshot


class CheckFailed(Exception):
    """What was found after writing is not what the plan said. The text names the difference."""


@dataclass(frozen=True)
class State:
    files: dict          # every file directly in the data folder -> sha256
    problems: tuple      # the read problems: (file, place without list positions, message, what was there)


def capture(data: Path) -> State:
    """The state of the data folder. Raises `CheckFailed` when it cannot be read (an unreadable file, no project)."""
    try:
        files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted(Path(data).iterdir()) if p.is_file()}
    except OSError as e:
        raise CheckFailed(f"the data folder cannot be read ({e.strerror or e})") from None
    return State(files, _problems(data))


def _problems(data: Path) -> tuple:
    try:
        problems = read_snapshot(data).walk.problems
        values = {}                                 # a file is read once, and only when it has a problem
        return tuple(_problem_key(p, _file_value(Path(data), p.file, values)) for p in problems)
    except (ProjectError, OSError) as e:
        raise CheckFailed(f"the project cannot be read: {e}") from None


def _file_value(data: Path, name: str, cache: dict):
    if name not in cache:
        try:
            cache[name] = json.loads((data / name).read_bytes().decode("utf-8-sig"))
        except (OSError, ValueError):
            cache[name] = None
    return cache[name]


def _problem_key(problem, file_value=None) -> tuple:
    """A read problem as (file, place, message, what was there). The place leaves out the position of the entry in
    a command list: a command added before an unreadable entry moves that entry, and must not make the old problem
    look new. What was there (a short signature of the offending value) keeps a *different* unreadable entry from
    passing as the old one that was removed. Problems are counted, so a second one of a kind is still new."""
    place, after_list = [], False
    for step in problem.path:
        if after_list and isinstance(step, int):
            place.append("*")
        else:
            place.append(str(step))
        after_list = step == "list"
    return (problem.file, "/".join(place), problem.message, _signature(file_value, problem.path))


def _signature(value, path) -> str:
    """A short fingerprint of the JSON at `path` in `value` ("" when it cannot be found: then the place and the
    message alone decide)."""
    try:
        for step in path:
            value = value[step]
        text = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    except (KeyError, IndexError, TypeError, ValueError):
        return ""
    return hashlib.sha256(text.encode("ascii")).hexdigest()[:16]


def verify_text_result(data: Path, plan, before: State, changed: dict) -> None:
    after = capture(data)
    _nothing_else_changed(before, after, changed)
    for name in sorted(changed):
        value = _read(data / name, name)
        mine = [c for c in plan.changes if c.file == name]
        _lists_equal_the_text(name, value, mine)
        _prints_and_reads_back(name, value, mine)
    new = Counter(after.problems) - Counter(before.problems)
    if new:
        raise CheckFailed("the project now has read problems it did not have before: " +
                          "; ".join(sorted(f"{f} at {where}: {message}" for f, where, message, _ in new)))


def _nothing_else_changed(before: State, after: State, changed: dict) -> None:
    if set(before.files) != set(after.files):
        gone = sorted(set(before.files) - set(after.files))
        new = sorted(set(after.files) - set(before.files))
        raise CheckFailed("the files in the data folder are not the same as before "
                          f"(missing: {', '.join(gone) or 'none'}; new: {', '.join(new) or 'none'})")
    for name, sha in sorted(after.files.items()):
        if name in changed:
            if sha != hashlib.sha256(changed[name]).hexdigest():
                raise CheckFailed(f"{name} is not what was written")
        elif sha != before.files[name]:
            raise CheckFailed(f"{name} changed although the text did not name it")


def _read(path: Path, name: str):
    try:
        return json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        raise CheckFailed(f"{name} cannot be read back ({e})") from None


def _lists_equal_the_text(name: str, value, changes: list) -> None:
    for change in changes:
        try:
            found = value
            for step in change.path:
                found = found[step]
        except (KeyError, IndexError, TypeError):
            raise CheckFailed(f"{change.label} is not in {name} any more") from None
        if not same_json(found, change.new):
            raise CheckFailed(f"{change.label} does not say what the text said")


def _prints_and_reads_back(name: str, value, changes: list) -> None:
    try:
        parsed = parse_text(print_file(name, value))
    except ParseError as e:
        raise CheckFailed(f"{name} was written, but printing it again gives text the tool cannot read "
                          f"(line {e.line}: {e.message})") from None
    read = {(p.owner_id, p.page): p.records for p in parsed.lists}
    for change in changes:
        if change.key not in read or not same_json(read[change.key], change.new):
            raise CheckFailed(f"{change.label}: printing it again does not give the text's list")
