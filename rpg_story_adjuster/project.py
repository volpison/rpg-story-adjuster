"""The boundary for reading a game's data folder: which files exist, and their parsed contents.

Reads only; nothing here writes. Parsing uses the standard `json` module: a scan needs values, not byte
ranges. Anything that will *change* a file re-reads it through `span.parse_with_spans`, which is stricter
(it refuses duplicate keys), so a plan built on a file that the strict reader refuses fails before a byte
is written.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster.model import Problem, Walk
from rpg_story_adjuster.speed import without_gc
from rpg_story_adjuster.walker import is_map_file, walk_file

# files read for event commands or for conditions that start them
EVENT_FILES = ("CommonEvents.json", "Troops.json", "Enemies.json")


class ProjectError(Exception):
    """The folder cannot be used as a game project. The text is meant for the user."""


def data_folder(project: Path) -> Path:
    """The folder with the game's data files: the given folder if it holds them, else its `data` folder."""
    project = Path(project)
    for candidate in (project, project / "data"):
        if candidate.is_dir() and (candidate / "System.json").is_file():
            return candidate
    raise ProjectError(f"{project.name or project} does not look like an RPG Maker MZ project: "
                       "no data folder with System.json was found. Choose the folder that contains it, "
                       "or its `data` folder.")


def event_file_names(folder: Path) -> list:
    """The names of the data files that hold event commands, in a stable order."""
    names = [p.name for p in Path(folder).iterdir() if p.is_file() and is_map_file(p.name)]
    names += [n for n in EVENT_FILES if (Path(folder) / n).is_file()]
    return sorted(names)


@dataclass(frozen=True)
class Part:
    """What one data file gave: the checksum of the bytes read, its parsed value (None when it was not kept or
    could not be parsed), its own walk and the problems met while reading it. Two reads of a file with the same
    checksum give the same part, so a part can be reused instead of read again."""
    signature: str
    data: object
    walk: Walk
    problems: tuple
    non_finite: bool = False       # the file holds a number JSON cannot write back (NaN, Infinity, 1e400)


_INFINITY = float("inf")


def parse_json(text: str) -> tuple:
    """(the parsed value, whether it holds a number that is NaN or infinite). The check is made while the text is
    read, on the numbers with a fraction or exponent and the words NaN and Infinity, which is all there is to look
    at: walking the finished value to look for them cost a fifth of opening a large project."""
    found = []

    def number(token):
        value = float(token)
        if value != value or value in (_INFINITY, -_INFINITY):
            found.append(True)
        return value

    def constant(name):
        found.append(True)
        return {"NaN": float("nan"), "Infinity": _INFINITY, "-Infinity": -_INFINITY}[name]

    value = json.loads(text, parse_float=number, parse_constant=constant)
    # The hooks also see a number that a repeated key later overwrote, so a file they flagged is looked at once more,
    # in the value that was kept. That walk happens only for the rare flagged file.
    return value, bool(found) and _holds_non_finite(value)


def _holds_non_finite(value) -> bool:
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, float):
            if v != v or v in (_INFINITY, -_INFINITY):
                return True
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return False


def report(progress: Callable | None, text: str, done: int | None = None, total: int | None = None) -> None:
    """Tell a caller what is happening: `progress(text, done, total)` (done/total count files when known).
    Best effort: a callback that fails must never change a result or skip a rollback, so its errors are dropped."""
    if progress is not None:
        try:
            progress(text, done, total)
        except Exception:                       # noqa: BLE001 - reporting never decides anything
            pass


@without_gc
def read_parts(folder: Path, previous: dict | None = None, keep: bool = False, walk: bool = True,
               progress: Callable | None = None) -> dict:
    """{file name: Part} for every event file, in file-name order. Each file is read once, so what was parsed and
    what was hashed cannot differ. A file whose bytes have the checksum of the same file in `previous` is not
    parsed again: its part is reused (that is what makes a second reading of a project after a change cheap).
    `keep` keeps the parsed values in the parts (for a caller that shows them); otherwise they are dropped to save
    memory. `walk=False` leaves out the walk of each file (for a caller that only wants the parsed values; such
    parts are not for `previous`). A file that could not be opened has no part with a signature: only a problem."""
    parts: dict = {}
    names = event_file_names(folder)
    for number, name in enumerate(names, 1):
        report(progress, f"Reading {name}", number, len(names))
        try:
            raw = (Path(folder) / name).read_bytes()
        except OSError as e:
            parts[name] = Part("", None, Walk(), (Problem(name, (), f"could not be opened ({e.strerror or e}), "
                                                                    "so it was not read"),))
            continue
        signature = hashlib.sha256(raw).hexdigest()          # also for a file that is not valid JSON
        old = (previous or {}).get(name)
        if old is not None and old.signature == signature and (old.data is not None or not keep):
            parts[name] = old
            continue
        try:
            data, non_finite = parse_json(raw.decode("utf-8-sig"))
        except ValueError as e:
            parts[name] = Part(signature, None, Walk(), (Problem(name, (), f"is not valid JSON ({e}), so it was "
                                                                          "not read"),))
        except RecursionError:
            parts[name] = Part(signature, None, Walk(), (Problem(name, (), "is nested far too deeply to be an RPG "
                                                                          "Maker file, so it was not read"),))
        else:
            parts[name] = Part(signature, data if keep else None, walk_file(name, data) if walk else Walk(), (),
                               non_finite)
    return parts


def join_parts(parts: dict) -> tuple:
    """(walk, read problems, signatures) of some parts: what `_load` and `walk_files` give, in the same order."""
    lists: list = []
    walk_problems: list = []
    slots: list = []
    problems: list = []
    signatures: dict = {}
    for name, part in parts.items():
        problems.extend(part.problems)
        if part.signature:
            signatures[name] = part.signature
        lists.extend(part.walk.lists)
        walk_problems.extend(part.walk.problems)
        slots.extend(part.walk.slots)
    return Walk(tuple(lists), tuple(problems) + tuple(walk_problems), tuple(slots)), problems, signatures


def load_files(folder: Path) -> tuple:
    """Parse every event file. Returns ({name: value}, [Problem]); a file that cannot be read is a
    Problem and is left out, the others are still returned."""
    files, problems, _ = _load(folder)
    return files, problems


def _load(folder: Path) -> tuple:
    """Like load_files, and the sha256 of the very bytes that were read ({name: hex}), also for a file that
    could not be parsed (so a later change to it is noticed). Each file is read once, so what was parsed and
    what was hashed cannot differ. A file that could not be opened has no signature (only a Problem)."""
    parts = read_parts(folder, keep=True, walk=False)
    # a file that parsed is kept even when its value is null (the walker says it is not a map); one that could
    # not be read has a problem and no value
    files = {name: part.data for name, part in parts.items() if part.signature and not part.problems}
    problems = [p for part in parts.values() for p in part.problems]
    signatures = {name: part.signature for name, part in parts.items() if part.signature}
    return files, problems, signatures


def walk_project(project: Path) -> Walk:
    """Every command list of the project at `project`, plus every problem met on the way."""
    folder = data_folder(project)
    return join_parts(read_parts(folder))[0]


@dataclass(frozen=True)
class Snapshot:
    """What a plan is built on: the walk, the checksum of every file the plan depends on, and the game's own
    limits. `signatures` covers every event file that was read (maps, CommonEvents, Troops, Enemies) and
    System.json (the limits come from it), so apply can refuse to write when any of them changed since."""
    walk: Walk
    signatures: dict = field(default_factory=dict)       # file name -> sha256 of the bytes that were read
    limits: dict = field(default_factory=dict)           # "switch" / "variable" -> the highest valid number
    parts: dict = field(default_factory=dict, compare=False, repr=False)   # what each file gave (reused by a re-read)


def read_snapshot(project: Path, previous: dict | None = None, keep: bool = False,
                  progress: Callable | None = None) -> Snapshot:
    """Read the project once and keep the evidence a plan needs. Reads only. `previous` is the `parts` of an
    earlier snapshot (or of a `viewmodel.Loaded`): files whose bytes have not changed since are not parsed again."""
    folder = data_folder(project)
    parts = read_parts(folder, previous, keep, progress=progress)
    walk, _, signatures = join_parts(parts)
    limits, system_signature = _system(folder)
    if system_signature:
        signatures["System.json"] = system_signature
    return Snapshot(walk, dict(sorted(signatures.items())), limits, parts)


def system_limits(folder: Path) -> dict:
    """The highest switch and variable number the game has (the engine ignores a write above it). Empty for a
    System.json that does not say."""
    return _system(folder)[0]


def system_names(folder: Path) -> dict:
    """The names the game gives its switches and variables: {"switch": {number: name}, "variable": {...}}, only
    for entries that have a name. Empty for a System.json that cannot be read or does not say."""
    try:
        data = json.loads((Path(folder) / "System.json").read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):          # RecursionError: a file nested far too deep
        return {"switch": {}, "variable": {}}
    out: dict = {"switch": {}, "variable": {}}
    if isinstance(data, dict):
        for key, kind in (("switches", "switch"), ("variables", "variable")):
            names = data.get(key)
            if isinstance(names, list):
                out[kind] = {i: name.strip() for i, name in enumerate(names)
                             if i > 0 and isinstance(name, str) and name.strip()}
    return out


@dataclass(frozen=True)
class MapName:
    """What MapInfos.json says about one map: its name and where it sits in the editor's map tree."""
    name: str                                            # as the editor shows it ("" when it has none)
    path: tuple                                          # the names from the top map down to this one
    parent: int = 0                                      # the id of the map it sits under (0: the top level)
    order: int = 0                                       # its place in the editor's list (editor only)


def map_names(folder: Path) -> dict:
    """{"Map028.json": MapName} from MapInfos.json, for display only. Empty for a file that is missing or cannot be
    read; an entry that is not a map is left out; a parent that is missing, or a loop of parents, ends the path
    there. Reads only, never raises. (`expanded`, `scrollX` and `scrollY` are the editor's own state: not read.)"""
    try:
        data = json.loads((Path(folder) / "MapInfos.json").read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(data, list):
        return {}
    entries: dict = {}
    for entry in data:
        number = entry.get("id") if isinstance(entry, dict) else None
        if isinstance(number, int) and not isinstance(number, bool) and number > 0:
            entries[number] = entry

    def label(number: int, entry: dict) -> str:
        name = entry.get("name")
        return name.strip() if isinstance(name, str) and name.strip() else f"Map{number:03d}"

    out: dict = {}
    for number, entry in entries.items():
        path, seen, here = [], set(), number
        while here in entries and here not in seen:        # up through the parents, never in a loop
            seen.add(here)
            path.append(label(here, entries[here]))
            parent = entries[here].get("parentId")
            here = parent if isinstance(parent, int) and not isinstance(parent, bool) else 0
        parent_id = entry.get("parentId")
        order = entry.get("order")
        name = entry.get("name")
        out[f"Map{number:03d}.json"] = MapName(
            name.strip() if isinstance(name, str) else "", tuple(reversed(path)),
            parent_id if isinstance(parent_id, int) and not isinstance(parent_id, bool) else 0,
            order if isinstance(order, int) and not isinstance(order, bool) else 0)
    return out


def _system(folder: Path) -> tuple:
    """(limits, sha256 of the System.json bytes that were read, or "" when it could not be read)."""
    try:
        raw = (Path(folder) / "System.json").read_bytes()
    except OSError:
        return {}, ""
    signature = hashlib.sha256(raw).hexdigest()
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return {}, signature
    limits = {}
    if isinstance(data, dict):
        for key, kind in (("switches", "switch"), ("variables", "variable")):
            names = data.get(key)
            if isinstance(names, list) and names:
                limits[kind] = len(names) - 1            # the list starts with null at position 0
    return limits, signature
