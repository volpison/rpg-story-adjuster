"""The shared vocabulary: a command as the file has it, and where it sits.

Plain frozen data, no behaviour that reads a file. A `Record` is evidence: what the file says, never an
interpretation. The scanner, the planner and the patcher all name a place by the same `path` (a tuple of
object keys and list positions into the file's JSON), so a hit, a plan and a patch point at the same bytes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

Path = tuple        # of str (object keys) and int (list positions), the same paths span.py uses

COMMANDS = "commands"   # an event command list: records have code, indent, parameters
ROUTE = "route"         # a movement route list: records have code and (usually) parameters, no indent


@dataclass(frozen=True)
class Record:
    """One command exactly as the file has it."""
    code: int
    indent: int | None                  # None for movement route steps, which have no indent
    parameters: list | None             # None when the file has no "parameters" entry (route steps may omit it)
    index: int                          # position in its list
    path: Path                          # where this record sits in its file
    extra: tuple = ()                   # (key, value) for every key beyond code, indent and parameters, in file order
    source: Any = field(default=None, compare=False, repr=False)   # the dict as the file has it (key order too)

    @property
    def params(self) -> list:
        """The parameters for code that only reads them: an absent entry reads as no parameters."""
        return self.parameters if self.parameters is not None else []


@dataclass(frozen=True)
class CommandList:
    """One list of records and where it belongs."""
    file: str                           # the file name inside the data folder, e.g. "Map001.json"
    path: Path                          # where the list sits in the file
    kind: str                           # COMMANDS or ROUTE
    label: str                          # for people: "Map001.json · event 3 (Innkeeper) · page 1"
    records: tuple = ()
    size: int = -1                      # how many entries the list has in the file (records may be fewer: skipped ones)
    memo: dict = field(default_factory=dict, init=False, compare=False, repr=False)   # what was worked out from it


@dataclass(frozen=True)
class Slot:
    """A switch or variable ID that sits outside any command list: an event page's conditions, a troop page's
    switch, a common event's trigger switch, an enemy action's switch. `path` points at the number itself."""
    file: str
    path: Path
    label: str                          # the page, common event or enemy, for people
    kind: str                           # "switch" or "variable"
    number: int
    what: str                           # "page condition (switch 1)", "common event trigger (parallel)", ...


@dataclass(frozen=True)
class Problem:
    """Something in a file the walker could not read. Reported, never hidden, never a crash."""
    file: str
    path: Path
    message: str                        # plain words: what is wrong and that it was skipped

    def __str__(self) -> str:
        where = "/".join(str(step) for step in self.path)
        return f"{self.file}{' at ' + where if where else ''}: {self.message}"


@dataclass(frozen=True)
class Walk:
    """The result of walking some files: every list that could be read, and every problem."""
    lists: tuple = ()
    problems: tuple = ()
    slots: tuple = ()                   # Slot: IDs outside command lists, only those the engine actually uses

    def records(self):
        for command_list in self.lists:
            yield from command_list.records


def describe(label: str, record: Record) -> str:
    """A place for people: the list's label and the command's position (1-based, as the editor counts)."""
    return f"{label} · command {record.index + 1}"
