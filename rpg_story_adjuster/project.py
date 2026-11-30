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
    files: dict = {}
    problems: list = []
    for name in event_file_names(folder):
        try:
            files[name] = json.loads((Path(folder) / name).read_bytes().decode("utf-8-sig"))
        except OSError as e:
            problems.append(Problem(name, (), f"could not be opened ({e.strerror or e}), so it was not read"))
        except ValueError as e:
            problems.append(Problem(name, (), f"is not valid JSON ({e}), so it was not read"))
    return files, problems


def walk_project(project: Path) -> Walk:
    """Every command list of the project at `project`, plus every problem met on the way."""
    folder = data_folder(project)
    files, problems = load_files(folder)
    walk = walk_files(files)
    return Walk(walk.lists, tuple(problems) + walk.problems, walk.slots)


@dataclass(frozen=True)
class Snapshot:
    """What a plan is built on: the walk, the checksum of every file that was read, and the game's own limits.
    `signatures` lets apply refuse to write when a file changed after it was read."""
    walk: Walk
    signatures: dict = field(default_factory=dict)       # file name -> sha256 of its bytes
    limits: dict = field(default_factory=dict)           # "switch" / "variable" -> the highest valid number


def read_snapshot(project: Path) -> Snapshot:
    """Read the project once and keep the evidence a plan needs. Reads only."""
    folder = data_folder(project)
    files, problems = load_files(folder)
    walk = walk_files(files)
    walk = Walk(walk.lists, tuple(problems) + walk.problems, walk.slots)
    signatures = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in sorted(files)}
    return Snapshot(walk, signatures, system_limits(folder))


def system_limits(folder: Path) -> dict:
    """The highest switch and variable number the game has (the engine ignores a write above it). Empty for a
    System.json that does not say."""
    try:
        data = json.loads((Path(folder) / "System.json").read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    limits = {}
    if isinstance(data, dict):
        for key, kind in (("switches", "switch"), ("variables", "variable")):
            names = data.get(key)
            if isinstance(names, list) and names:
                limits[kind] = len(names) - 1            # the list starts with null at position 0
    return limits
