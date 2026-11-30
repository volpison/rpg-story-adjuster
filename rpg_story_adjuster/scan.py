"""Where is switch (or variable) N used? Pure: a walk in, a result out.

The scanner asks the command table which parameter slots of each command hold a switch or variable ID, and
reports the ones that hold N. It decides nothing about commands itself, and it never changes anything.

What it reports:
  hits     slots that hold exactly N and can be changed by editing one number (or, for a range of one ID such
           as Control Switches 10 to 10, the two numbers of the range).
  ranges   Control Switches / Variables ranges that contain N among other IDs (10 to 15 contains 12). One
           number cannot be edited to move just N, so these are reported apart, never as hits.
  coverage how much of the project was and was not looked at: command lists and commands read, problems met,
           commands that can hold an ID but are not read yet (movement routes, plugin commands), and command
           codes the project does not know. "No hits" must never be read as "nothing there" when part of the
           project was not looked at.

Not searched yet (the result says so): script literals such as `$gameSwitches.value(10)`, text codes such as
`\\S[10]` and `\\V[10]`, page conditions, and the other places outside command lists.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import COMMANDS, Path, Walk

SWITCH = "switch"
VARIABLE = "variable"

NOT_SEARCHED = (
    "script literals such as $gameSwitches.value(10) and $gameVariables.value(10)",
    "text codes such as \\S[10] and \\V[10]",
    "page conditions, enemy action conditions and common event trigger switches",
)


@dataclass(frozen=True)
class Hit:
    """A command slot that holds the ID. `slots` are the positions in `parameters` to change: one, or two for
    a range of a single ID."""
    file: str
    path: Path                  # the command's place in its file
    label: str                  # the page or common event, for people
    index: int                  # the command's position in its list (0-based)
    code: int
    command: str                # the command's name
    use: str                    # "set", "read" or "condition"
    slots: tuple


@dataclass(frozen=True)
class RangeHit:
    """A range that contains the ID among others. It cannot be rewritten by changing one number."""
    file: str
    path: Path
    label: str
    index: int
    code: int
    command: str
    use: str
    first: int
    last: int
    slots: tuple


@dataclass(frozen=True)
class Coverage:
    lists: int = 0                                   # command lists read
    commands: int = 0                                # event commands read
    route_lists: int = 0                             # movement route lists seen (their steps are not searched)
    autonomous_routes: int = 0                       # of those, the pages' own movement (not from a 205 command)
    problems: tuple = ()                             # what the walker could not read
    gaps: dict = field(default_factory=dict)         # code -> number of commands that can hold an ID, not read yet
    unknown: dict = field(default_factory=dict)      # code -> number of commands the project does not know


@dataclass(frozen=True)
class ScanResult:
    kind: str
    id: int
    hits: tuple = ()
    ranges: tuple = ()
    coverage: Coverage = Coverage()

    @property
    def files(self) -> list:
        return sorted({h.file for h in self.hits})


def scan(walk: Walk, kind: str, id_: int) -> ScanResult:
    """Find every use of the switch or variable `id_` in the command lists of `walk`."""
    if kind not in (SWITCH, VARIABLE):
        raise ValueError(f"kind must be {SWITCH!r} or {VARIABLE!r}")
    if type(id_) is not int or id_ < 1:
        raise ValueError("an ID is a whole number from 1")
    hits, ranges = [], []
    lists = commands = route_lists = autonomous = 0
    gaps: dict = {}
    unknown: dict = {}
    for command_list in walk.lists:
        if command_list.kind != COMMANDS:
            route_lists += 1                         # movement route steps are not event commands
            if command_list.path[-2:] == ("moveRoute", "list"):
                autonomous += 1
            continue
        lists += 1
        for record in command_list.records:
            commands += 1
            status = table.coverage_of(record.code)
            if status == "gap":
                gaps[record.code] = gaps.get(record.code, 0) + 1
            elif status == "unknown":
                unknown[record.code] = unknown.get(record.code, 0) + 1
            if status != "table":
                continue
            spec = table.get(record.code)
            for role in spec.roles(record.params):
                found = _match(role, kind, id_, record.params)
                if found is None:
                    continue
                common = (command_list.file, record.path, command_list.label, record.index, record.code,
                          spec.name, role.use)
                if found[0] == "hit":
                    hits.append(Hit(*common, found[1]))
                else:
                    ranges.append(RangeHit(*common, found[1], found[2], found[3]))
    coverage = Coverage(lists, commands, route_lists, autonomous, walk.problems, dict(sorted(gaps.items())),
                        dict(sorted(unknown.items())))
    return ScanResult(kind, id_, tuple(hits), tuple(ranges), coverage)


def _match(role, kind: str, id_: int, params: list):
    """None (no match), ("hit", slots) or ("range", first, last, slots) for one role."""
    if role.kind == kind:                                           # a single switch or variable slot
        return ("hit", (role.index,)) if _is_int(params[role.index]) and params[role.index] == id_ else None
    if role.kind == kind + "_range":
        first, last = params[role.index], params[role.end_index]
        if not (_is_int(first) and _is_int(last)):
            return None
        if first == last == id_:
            return ("hit", (role.index, role.end_index))
        if first <= id_ <= last and first != last:
            return ("range", first, last, (role.index, role.end_index))
    return None


def _is_int(value) -> bool:
    return type(value) is int
