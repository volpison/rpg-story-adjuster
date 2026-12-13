"""The boundary for reading a game's data folder: which files exist, and their parsed contents.

Reads only; nothing here writes. Parsing uses the standard `json` module: a scan needs values, not byte
ranges. Anything that will *change* a file re-reads it through `span.parse_with_spans`, which is stricter
(it refuses duplicate keys), so a plan built on a file that the strict reader refuses fails before a byte
is written.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster.model import Problem, Walk
from rpg_story_adjuster.walker import is_map_file, walk_files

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


def load_files(folder: Path) -> tuple:
    """Parse every event file. Returns ({name: value}, [Problem]); a file that cannot be read is a
    Problem and is left out, the others are still returned."""
    files, problems, _ = _load(folder)
    return files, problems


def _load(folder: Path) -> tuple:
    """Like load_files, and the sha256 of the very bytes that were read ({name: hex}), also for a file that
    could not be parsed (so a later change to it is noticed). Each file is read once, so what was parsed and
    what was hashed cannot differ. A file that could not be opened has no signature (only a Problem)."""
    files: dict = {}
    problems: list = []
    signatures: dict = {}
    for name in event_file_names(folder):
        try:
            raw = (Path(folder) / name).read_bytes()
            signatures[name] = hashlib.sha256(raw).hexdigest()      # also for a file that is not valid JSON
            files[name] = json.loads(raw.decode("utf-8-sig"))
        except OSError as e:
            problems.append(Problem(name, (), f"could not be opened ({e.strerror or e}), so it was not read"))
        except ValueError as e:
            problems.append(Problem(name, (), f"is not valid JSON ({e}), so it was not read"))
        except RecursionError:
            problems.append(Problem(name, (), "is nested far too deeply to be an RPG Maker file, so it was not read"))
    return files, problems, signatures


def walk_project(project: Path) -> Walk:
    """Every command list of the project at `project`, plus every problem met on the way."""
    folder = data_folder(project)
    files, problems = load_files(folder)
    walk = walk_files(files)
    return Walk(walk.lists, tuple(problems) + walk.problems, walk.slots)


@dataclass(frozen=True)
class Snapshot:
    """What a plan is built on: the walk, the checksum of every file the plan depends on, and the game's own
    limits. `signatures` covers every event file that was read (maps, CommonEvents, Troops, Enemies) and
    System.json (the limits come from it), so apply can refuse to write when any of them changed since."""
    walk: Walk
    signatures: dict = field(default_factory=dict)       # file name -> sha256 of the bytes that were read
    limits: dict = field(default_factory=dict)           # "switch" / "variable" -> the highest valid number


def read_snapshot(project: Path) -> Snapshot:
    """Read the project once and keep the evidence a plan needs. Reads only."""
    folder = data_folder(project)
    files, problems, signatures = _load(folder)
    walk = walk_files(files)
    walk = Walk(walk.lists, tuple(problems) + walk.problems, walk.slots)
    limits, system_signature = _system(folder)
    if system_signature:
        signatures["System.json"] = system_signature
    return Snapshot(walk, dict(sorted(signatures.items())), limits)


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
