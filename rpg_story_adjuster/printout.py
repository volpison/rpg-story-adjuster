"""Printing a project's event files as text, to the console or to a folder. Reads the project, never writes
to it: the folder that receives the files must be outside the game's data folder.

The text itself is `printer.py`; this module chooses the files, checks the target folder and writes."""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster.printer import print_file
from rpg_story_adjuster.project import ProjectError, data_folder, load_files
from rpg_story_adjuster.walker import walk_files

EXTENSION = ".rpgsa"


@dataclass
class PrintReport:
    written: list = field(default_factory=list)         # the names of the files written
    problems: list = field(default_factory=list)        # sentences: files that could not be read or written
    lines: int = 0
    raw_lines: int = 0                                  # commands that have no words yet (or could not be said)
    raw_lists: int = 0                                  # whole lists written as `raw list`


def _has_no_lists(text: str) -> bool:
    """Is the text only its header lines, the `file` line and `end file`?"""
    return all(line.startswith(("#!", "file ", "end file")) for line in text.splitlines())


def text_name(name: str) -> str:
    """`Map014.json` -> `Map014.rpgsa`."""
    return (name[:-5] if name.lower().endswith(".json") else name) + EXTENSION


def print_one(project: Path, name: str, event: int | None = None, page: int | None = None) -> tuple:
    """`(text, problems)`: the text of one data file (or of one event or page of it) of the project, for
    reading (with a `#` line of trigger and conditions under each page), and the sentences about what could not
    be printed (a page whose list is not a list)."""
    files, problems = load_files(data_folder(Path(project)))
    if name not in files:
        problem = next((p for p in problems if p.file == name), None)
        if problem is not None:
            raise ProjectError(f"{name} {problem.message}.")
        raise ProjectError(f"{name} is not one of this project's event files. Files with events here: "
                           + (", ".join(sorted(files)) or "none") + ".")
    text = print_file(name, files[name], event, page, describe=True)
    if (event is not None or page is not None) and _has_no_lists(text):
        wanted = f"event {event}" if event is not None else "any event"
        raise ProjectError(f"{name} has no {wanted}" + (f", page {page}" if page is not None else "")
                           + " with commands.")
    return text, [f"{p}." for p in walk_files({name: files[name]}).problems]


def print_project(project: Path, out: Path, only: str | None = None) -> PrintReport:
    """Write one `.rpgsa` file per event file of the project (or just `only`) into the folder `out`."""
    folder = data_folder(Path(project))
    out = _checked_folder(Path(out), folder)
    files, problems = load_files(folder)
    report = PrintReport(problems=[f"{p.file} {p.message}." for p in problems if only in (None, p.file)])
    report.problems += [f"{p}." for p in walk_files({n: v for n, v in files.items() if only in (None, n)}).problems]
    if only is not None and only not in files:
        raise ProjectError(report.problems[0] if report.problems else
                           f"{only} is not one of this project's event files. Files with events here: "
                           + (", ".join(sorted(files)) or "none") + ".")
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ProjectError(f"Could not create the folder {out}: {e.strerror or e}.") from None
    for name in sorted(files):
        if only not in (None, name):
            continue
        text = print_file(name, files[name])
        if _has_no_lists(text):                           # a file with no command list (Enemies.json, say)
            continue
        try:
            _write(out / text_name(name), text.encode("utf-8"))
        except OSError as e:
            report.problems.append(f"{text_name(name)} could not be written ({e.strerror or e}).")
            continue
        report.written.append(text_name(name))
        for line in text.split("\n"):
            report.lines += 1
            stripped = line.lstrip(" ")
            if stripped == "raw list":
                report.raw_lists += 1
            elif stripped.startswith("raw "):
                report.raw_lines += 1
    return report


def _write(path: Path, data: bytes) -> None:
    """Write `data` as the file `path` without ever following what is already there: a new file next to it
    replaces the name (a link, or a file that something else is linked to, is replaced and left as it was)."""
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(temporary, "xb") as handle:               # "x": never opens what already exists, nor a link
            handle.write(data)
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def _checked_folder(out: Path, data: Path) -> Path:
    """The folder to write into, or a ProjectError: it must not be a file nor inside the game's data folder
    (compared after resolving links, so a link to the data folder does not get through)."""
    target, source = Path(os.path.realpath(out)), Path(os.path.realpath(data))
    if target.exists() and not target.is_dir():
        raise ProjectError(f"{out} is a file, not a folder. Choose a folder for the text files.")
    same = os.path.normcase(str(target)) == os.path.normcase(str(source))
    inside = any(os.path.normcase(str(p)) == os.path.normcase(str(source)) for p in target.parents)
    if same or inside:
        raise ProjectError("The text files must not be written inside the game's data folder. "
                           "Choose another folder; the project is never changed by printing.")
    return target
