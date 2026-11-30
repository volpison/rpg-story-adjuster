"""Where is switch (or variable) N used? Pure: a walk in, a result out.

The scanner asks the command table which parameter slots of each command hold a switch or variable ID, and
reports the ones that hold N. It decides nothing about commands itself, and it never changes anything.

What it reports:
  hits     slots that hold exactly N and can be changed by editing one number (or, for a range of one ID such
           as Control Switches 10 to 10, the two numbers of the range).
  ranges   Control Switches / Variables ranges that contain N among other IDs (10 to 15 contains 12). One
           number cannot be edited to move just N, so these are reported apart, never as hits.
  coverage how much of the project was and was not looked at: command lists and commands read, problems met,
           commands that can hold an ID but are not read yet (plugin commands), and command
           codes the project does not know. "No hits" must never be read as "nothing there" when part of the
           project was not looked at.

  scripts  script text (Script commands, script conditions, script operands) that names the switch or variable
           as `$gameSwitches.value(10)` and the like (see `strings`). A script is searched as one text: the
           lines of a Script command and its continuations are joined.
  texts    `\\V[10]` in message text (Show Text, Show Choices, scrolling text, speaker names). Variables only:
           core MZ has no text code for switches.
  dynamic  script or text references to a switch or variable of that kind whose number is not a plain whole
           number (`$gameVariables.value(x)`). They may or may not be this ID; they are listed, never counted
           as hits and never edited.

  conditions  switches and variables outside command lists that the engine reads: an event page's conditions
           (switch 1, switch 2, "variable at least"), a troop page's switch, a common event's trigger switch
           (autorun and parallel), and an enemy action's switch condition. A condition that is switched off
           in the editor keeps a leftover ID that the engine ignores; it is not listed.

  routes   the steps of every movement route (a Set Movement Route command's route and each event page's own
           movement): Switch ON and Switch OFF hold a switch ID, Script holds script text. They are reported
           with the other hits, marked as route steps.

Not searched yet (the result says so): plugin commands, and scripts that reach a switch or variable by another
name.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from rpg_story_adjuster import strings
from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import COMMANDS, Path, Walk

SWITCH = "switch"
VARIABLE = "variable"

NOT_SEARCHED = (
    "scripts that reach a switch or variable by another name (for example through a saved copy of $gameSwitches)",
    "plugin command arguments and plugin parameters",
    "message codes in database text (descriptions, system messages)",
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
    step: bool = False          # a movement route step, not an event command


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
class TextHit:
    """A script or message text that names the ID. `number` is None for a dynamic reference. Not editable by
    one number patch yet, so it is reported, not planned."""
    file: str
    path: Path
    label: str
    index: int
    code: int
    command: str
    where: str                  # "script" or "text"
    how: str                    # "read", "set", "uses" (scripts) or "text"
    number: int | None
    context: str                # "code", "comment" or "string"
    snippet: str
    step: bool = False          # a movement route step, not an event command


@dataclass(frozen=True)
class SlotHit:
    """An ID outside the command lists (a condition or trigger) that is the one looked for. `path` points at the
    number, so it can be edited like a command slot."""
    file: str
    path: Path
    label: str
    what: str


@dataclass(frozen=True)
class Coverage:
    lists: int = 0                                   # command lists read
    commands: int = 0                                # event commands read
    route_lists: int = 0                             # movement route lists read (their steps are searched)
    autonomous_routes: int = 0                       # of those, the pages' own movement (not from a 205 command)
    problems: tuple = ()                             # what the walker could not read
    gaps: dict = field(default_factory=dict)         # code -> number of commands that can hold an ID, not read yet
    unknown: dict = field(default_factory=dict)      # code -> number of commands the project does not know
    unknown_steps: dict = field(default_factory=dict)  # code -> number of movement route steps not known


@dataclass(frozen=True)
class ScanResult:
    kind: str
    id: int
    hits: tuple = ()
    ranges: tuple = ()
    coverage: Coverage = Coverage()
    scripts: tuple = ()
    texts: tuple = ()
    dynamic: tuple = ()
    conditions: tuple = ()

    @property
    def files(self) -> list:
        return sorted({h.file for h in self.hits})


def scan(walk: Walk, kind: str, id_: int) -> ScanResult:
    """Find every use of the switch or variable `id_` in the command lists of `walk`."""
    if kind not in (SWITCH, VARIABLE):
        raise ValueError(f"kind must be {SWITCH!r} or {VARIABLE!r}")
    if type(id_) is not int or id_ < 1:
        raise ValueError("an ID is a whole number from 1")
    hits, ranges, scripts, texts, dynamic = [], [], [], [], []
    lists = commands = route_lists = autonomous = 0
    gaps: dict = {}
    unknown: dict = {}
    unknown_steps: dict = {}
    for command_list in walk.lists:
        if command_list.kind != COMMANDS:
            route_lists += 1                         # a movement route: its steps have their own code table
            if command_list.path[-2:] == ("moveRoute", "list"):
                autonomous += 1
            _scan_route(command_list, kind, id_, hits, scripts, dynamic, unknown_steps)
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
                if role.kind in ("script", "text"):
                    continue                                 # searched below, as whole texts
                found = _match(role, kind, id_, record.params)
                if found is None:
                    continue
                common = (command_list.file, record.path, command_list.label, record.index, record.code,
                          spec.name, role.use)
                if found[0] == "hit":
                    hits.append(Hit(*common, found[1]))
                else:
                    ranges.append(RangeHit(*common, found[1], found[2], found[3]))
        for found in _text_hits(command_list, kind, id_):
            if found.number is None:
                dynamic.append(found)
            elif found.where == "script":
                scripts.append(found)
            else:
                texts.append(found)
    conditions = tuple(SlotHit(s.file, s.path, s.label, s.what)
                       for s in walk.slots if s.kind == kind and s.number == id_)
    coverage = Coverage(lists, commands, route_lists, autonomous, walk.problems, dict(sorted(gaps.items())),
                        dict(sorted(unknown.items())), dict(sorted(unknown_steps.items())))
    return ScanResult(kind, id_, tuple(hits), tuple(ranges), coverage, tuple(scripts), tuple(texts),
                      tuple(dynamic), conditions)


def _scan_route(command_list, kind: str, id_: int, hits: list, scripts: list, dynamic: list, unknown: dict) -> None:
    """The steps of one movement route: Switch ON / OFF hold a switch ID, Script holds script text."""
    for record in command_list.records:
        if record.code not in table.ROUTE_STEP_CODES:
            unknown[record.code] = unknown.get(record.code, 0) + 1
            continue
        step = table.route_step(record.code)
        if step is None:
            continue
        name, role = step
        label = f"{name} (movement route step)"
        if role.kind == "script":
            value = record.params[0] if record.params else None
            for ref in strings.script_refs(value):
                if ref.kind == kind and ref.number in (None, id_):
                    found = TextHit(command_list.file, record.path, command_list.label, record.index, record.code,
                                    label, "script", ref.how, ref.number, ref.context, ref.snippet, True)
                    (dynamic if ref.number is None else scripts).append(found)
        elif role.kind == kind and record.params and type(record.params[0]) is int and record.params[0] == id_:
            hits.append(Hit(command_list.file, record.path, command_list.label, record.index, record.code, label,
                            role.use, (role.index,), True))


def _text_hits(command_list, kind: str, id_: int) -> list:
    """Script and message-text references to `kind` in one command list (all of them when dynamic, only `id_`
    when a number)."""
    out = []
    block = None                                              # [first record, [records], [lines]] of a script
    blocks = []
    for record in command_list.records:
        if table.coverage_of(record.code) != "table":
            block = None                                      # any other command ends a script
            continue
        for role in table.get(record.code).roles(record.params):
            if role.kind not in ("script", "text") or role.index >= len(record.params):
                continue
            value = record.params[role.index]
            if role.kind == "script":
                if not isinstance(value, str):
                    continue
                if record.code == 655 and block is not None:
                    block[1].append(record)
                    block[2].append(value)
                else:
                    block = [record, [record], [value]]
                    blocks.append(block)
                continue
            block = None
            for text in (value if isinstance(value, list) else [value]):
                for ref in strings.text_refs(text):
                    if kind == VARIABLE and ref.number in (None, id_):
                        out.append(_text_hit(command_list, record, "text", ref))
        if record.code not in (355, 655):
            block = None
    for first, records, lines in blocks:
        text = "\n".join(lines)
        starts, at = [], 0
        for line in lines:
            starts.append(at)
            at += len(line) + 1
        for ref in strings.script_refs(text):
            if ref.kind != kind or ref.number not in (None, id_):
                continue
            line = max(i for i, s in enumerate(starts) if s <= ref.start)
            out.append(_text_hit(command_list, records[line], "script", ref))
    return out


def _text_hit(command_list, record, where: str, ref) -> TextHit:
    return TextHit(command_list.file, record.path, command_list.label, record.index, record.code,
                   table.get(record.code).name, where, ref.how, ref.number, ref.context, ref.snippet)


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
