"""Checking text files (`.rpgsa`) that were printed and then edited: can the tool read them back?

Reads the files, never writes anything, and does not need a project. The reading itself is `parser.py`; this
module chooses the files, decodes them and says what it found, one line per file, in the form editors and
terminals know how to jump from: `file:line:column: what to do`."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster.parser import ParseError, parse_text

EXTENSION = ".rpgsa"


@dataclass
class FileResult:
    path: str
    lists: int = 0                      # command lists read (when `error` is empty)
    commands: int = 0
    has_base: bool = True               # the text says which event logic it was printed from (needed to apply it)
    error: str = ""                     # a sentence, with `path:line:column:` first, when the file was refused


@dataclass
class TextReport:
    results: list = field(default_factory=list)

    @property
    def refused(self) -> list:
        return [r for r in self.results if r.error]

    @property
    def ok(self) -> bool:
        return bool(self.results) and not self.refused


class TextCheckError(Exception):
    """Nothing to check, or a path that is not there. The message says what to do."""


def find_files(paths) -> list:
    """The `.rpgsa` files named by the paths: a file as it is, a folder by the `.rpgsa` files directly in it."""
    found = []
    for raw in paths:
        path = Path(raw)
        try:
            if path.is_dir():
                inside = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() == EXTENSION)
                if not inside:
                    raise TextCheckError(f"There is no {EXTENSION} file in {raw}. Give the folder that `print --out` "
                                         "wrote, or the name of one file.")
                found.extend(inside)
            elif path.is_file():
                found.append(path)
            else:
                raise TextCheckError(f"{raw} is not a file or a folder. Check the spelling of the path.")
        except OSError as error:
            raise TextCheckError(f"{raw} could not be opened ({error.strerror or error}). Check that you are "
                                 "allowed to read it, or give another path.") from None
    return found


def read_text_file(path: Path):
    """Read and parse one text file: (ParsedFile, "") or (None, "path:line:column: what to do"). Never raises for
    a mistake in the file."""
    shown = str(path)
    try:
        data = path.read_bytes()
    except OSError as error:
        return None, f"{shown}: the file could not be read ({error.strerror or error})."
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        column = len(data[data.rfind(b"\n", 0, error.start) + 1:error.start].decode("utf-8", "replace")) + 1
        return None, (f"{shown}:{line}:{column}: this is not UTF-8 text. Save the file as UTF-8 "
                      "(in Notepad: Save As, Encoding: UTF-8).")
    try:
        return parse_text(text), ""
    except ParseError as error:
        return None, f"{shown}:{error.line}:{error.column}: {error.message}"


def check_file(path: Path) -> FileResult:
    """Read one text file back. Never raises for a mistake in the file; the result says what is wrong."""
    parsed, error = read_text_file(path)
    if parsed is None:
        return FileResult(str(path), error=error)
    return FileResult(str(path), lists=len(parsed.lists), commands=sum(len(p.records) for p in parsed.lists),
                      has_base=parsed.base is not None)


def check_text(paths) -> TextReport:
    return TextReport([check_file(p) for p in find_files(paths)])
