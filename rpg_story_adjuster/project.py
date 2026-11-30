"""The boundary for reading a game's data folder: which files exist, and their parsed contents.

Reads only; nothing here writes. Parsing uses the standard `json` module: a scan needs values, not byte
ranges. Anything that will *change* a file re-reads it through `span.parse_with_spans`, which is stricter
(it refuses duplicate keys), so a plan built on a file that the strict reader refuses fails before a byte
is written.
"""
from __future__ import annotations

import json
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
