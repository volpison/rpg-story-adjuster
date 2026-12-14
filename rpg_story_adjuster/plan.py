"""A plan to give switches or variables new numbers. Pure: a walk (and the game's limits) in, a plan out.

A plan is made from the scan of every old number and every new number. It changes nothing and writes nothing;
it says exactly which numbers would change (each one a path to a whole number, ready for `IntPatch`), which
uses of the old number it cannot edit, and why it refuses when it refuses.

Rules, each of them a refusal in `conflicts` so that nothing is left to guess:
  * pairs are checked as a whole: no number twice as old or as new, nothing "changed" to itself, numbers from 1;
  * a new number must exist in the game (the engine ignores a write above the last switch or variable);
  * a new number must not be used already. A number that the same plan moves away is free (swaps and chains
    work), but only for the uses the plan edits: a range, script or message that names it is not edited, so
    after the change it would silently mean something else;
  * a range that contains a new number is a use of it, for the same reason (unless that number is moved by the
    same plan: then the range is split, and the number leaves it).

A Control Switches or Control Variables command that sets a *range* containing an old number is split: the one
command becomes several in the same place (the IDs before, the new number alone, the IDs after), with the same
indent and the same other parameters. Every other ID of the range is still set, in the same order. The plan
carries the new command lists (`patches`, for `patch_lists`) with every number edit inside those lists already in
them; the edits elsewhere stay `changes` for `patch_ints` (`int_changes`).

Uses of an old number that the plan cannot edit (a script, a message text, or a range in a list that could not be
rebuilt) are listed as `left`. Applying a plan that has any of them needs the person's confirmation (`needs_confirmation`). A
number built by a script (`value(x)`) may or may not be the old one: it is a warning, not a stop.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from rpg_story_adjuster.model import COMMANDS, Path, Walk
from rpg_story_adjuster.patch import MAX_INT, ListPatch, same_json
from rpg_story_adjuster.scan import SWITCH, VARIABLE, Coverage, ScanResult, scan
from rpg_story_adjuster.speed import without_gc

_NAME = {SWITCH: "switch", VARIABLE: "variable"}
_PLURAL = {SWITCH: "switches", VARIABLE: "variables"}


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


@dataclass(frozen=True)
class Change:
    """One whole number in one file that the plan would replace."""
    file: str
    path: Path                  # where the number sits in its file
    label: str                  # the page, common event or enemy, for people
    where: str                  # "command 4", "step 2" or the kind of condition
    what: str                   # the command's name, or what the condition is
    kind: str
    old: int
    new: int


@dataclass(frozen=True)
class Split:
    """One Control Switches / Variables command whose range contains old numbers: it becomes `pieces`."""
    file: str
    path: Path                  # where the command sits in its file
    label: str
    where: str                  # "command 4"
    command: str                # the command's name
    kind: str
    first: int
    last: int
    pieces: tuple               # ((first, last), ...) in order: the IDs before, a moved ID alone, the IDs after
    moves: tuple                # ((old, new), ...) the numbers moved out of this range
    copies: tuple = ()          # ((old, n), ...) a moved number that the command also reads (its operand) is now
                                # read by n more commands


@dataclass(frozen=True)
class Left:
    """A use of an old number that this plan cannot edit."""
    category: str               # "range", "script", "message", "computed"
    kind: str
    old: int
    file: str
    label: str
    where: str
    detail: str


@dataclass(frozen=True)
class Plan:
    pairs: tuple                # (kind, old, new)
    changes: tuple = ()
    left: tuple = ()
    conflicts: tuple = ()       # plain sentences: why the plan cannot be applied
    warnings: tuple = ()
    signatures: dict = field(default_factory=dict)       # file -> sha256 at the time of the scan
    coverage: Coverage = Coverage()                      # what the scan could not read or did not know
    splits: tuple = ()                                   # Split: ranges that become several commands
    patches: dict = field(default_factory=dict)          # file -> tuple of ListPatch (new lists, edits inside them)

    @property
    def ok(self) -> bool:
        return not self.conflicts and bool(self.pairs)

    @property
    def incomplete(self) -> bool:
        """The search itself had holes: a file that could not be read, or a command or route step the project
        does not know. Uses of an old number may exist there, so applying needs confirmation too."""
        c = self.coverage
        return bool(c.problems or c.unknown or c.unknown_steps)

    @property
    def needs_confirmation(self) -> bool:
        return self.incomplete or any(item.category != "computed" for item in self.left)

    @property
    def files(self) -> list:
        return sorted({c.file for c in self.changes} | {s.file for s in self.splits})

    @property
    def int_changes(self) -> tuple:
        """The changes that are not inside a list the plan replaces: they are made by `patch_ints`."""
        return tuple(c for c in self.changes if not any(c.path[:len(p.path)] == p.path
                                                         for p in self.patches.get(c.file, ())))


@without_gc
def make_plan(walk: Walk, pairs, limits: dict | None = None, signatures: dict | None = None) -> Plan:
    """`pairs` is a list of (kind, old, new). `limits` is {"switch": highest, "variable": highest} (optional)."""
    pairs = tuple((kind, old, new) for kind, old, new in pairs)
    limits = limits or {}
    conflicts = _check_pairs(pairs, limits)
    if conflicts:
        return Plan(pairs, conflicts=tuple(conflicts), signatures=dict(signatures or {}))
    moving = {(kind, old) for kind, old, _ in pairs}
    scans: dict = {}

    def scanned(kind: str, number: int) -> ScanResult:
        if (kind, number) not in scans:
            scans[(kind, number)] = scan(walk, kind, number)
        return scans[(kind, number)]

    changes, left, warnings = [], [], []
    coverage = Coverage()
    for kind, old, new in pairs:
        result = scanned(kind, old)
        coverage = result.coverage                         # the same walk for every scan, so the same holes
        found = _changes_of(result, kind, old, new)
        kept = _left_of(result, kind, old)
        left.extend(kept)
        if not found and not kept and not result.ranges:
            warnings.append(f"{_label(kind, old)} is not used anywhere that was searched, so there is nothing "
                            "to change for it.")
        changes.extend(found)
        used = _blocking_uses(scanned(kind, new), edited_ones_move=(kind, new) in moving)
        if used:
            conflicts.append(f"{_label(kind, new)} is already used ({used}), so {_label(kind, old)} cannot "
                             "be given that number. Choose a number nobody uses.")
    seen = {}
    for change in changes:
        key = (change.file, change.path)
        if key in seen:                                   # one number belongs to one pair; a bug if not
            conflicts.append(f"Internal error: {change.file} at {'/'.join(map(str, change.path))} "
                             "would be changed twice. Nothing was planned.")
        seen[key] = change
    if any(item.category == "computed" for item in left):
        warnings.append("Some scripts build a number that may or may not be one of the old numbers; they are "
                        "listed and cannot be checked by reading.")
    if conflicts:
        return Plan(pairs, left=tuple(left), conflicts=tuple(conflicts), warnings=tuple(warnings),
                    signatures=dict(signatures or {}), coverage=coverage)
    changes.extend(_editor_copies(walk, changes, warnings))
    try:
        splits, patches, unsplit = _splits(walk, pairs, scanned, changes)
    except ValueError as e:                               # a bug, never a reason to write anything
        conflicts.append(f"{e}. Nothing was planned.")
        return Plan(pairs, left=tuple(left), conflicts=tuple(conflicts), warnings=tuple(warnings),
                    signatures=dict(signatures or {}), coverage=coverage)
    for r, kind, old, reason in unsplit:
        for k, o, n in pairs:                             # an unsplit range that holds a new number is a use of it
            if k == kind and r.first <= n <= r.last:
                conflicts.append(f"{kind} {n} is already used: a range of IDs {r.first} to {r.last} contains it "
                                 f"and cannot be split ({reason}). Choose a free number.")
    if conflicts:
        return Plan(pairs, left=tuple(left), conflicts=tuple(dict.fromkeys(conflicts)), warnings=tuple(warnings),
                    signatures=dict(signatures or {}), coverage=coverage)
    for r, kind, old, reason in unsplit:
        left.append(Left("range", kind, old, r.file, r.label, f"command {r.index + 1}",
                         f"{r.command}: IDs {r.first} to {r.last} ({reason})"))
    if unsplit:
        warnings.append("A range of IDs was not split (the reason is in its line below), so it stays as it is.")
    return Plan(pairs, tuple(sorted(changes, key=lambda c: (c.file, c.path))), tuple(left), (), tuple(warnings),
                dict(signatures or {}), coverage, tuple(splits), patches)


# --------------------------------------------------------------------------------------------

def _label(kind: str, number: int) -> str:
    return f"{_NAME[kind].capitalize()} {number}"


def _check_pairs(pairs: tuple, limits: dict) -> list:
    out = []
    if not pairs:
        return ["No numbers to change were given."]
    for kind, old, new in pairs:
        if kind not in _NAME:
            out.append(f"{kind!r} is not a switch or a variable.")
            continue
        if type(old) is not int or type(new) is not int or old < 1 or new < 1:
            out.append(f"{_label(kind, old)} to {new}: numbers start at 1 and must be whole numbers.")
            continue
        if old == new:
            out.append(f"{_label(kind, old)} to {new}: the old and the new number are the same.")
        if new > MAX_INT:
            out.append(f"{_label(kind, old)} to {new}: the number is too large; the game cannot read numbers "
                       f"above {MAX_INT} exactly.")
            continue
        top = limits.get(kind)
        if top is not None and new > top:
            out.append(f"{_label(kind, old)} to {new}: the game has only {top} {_PLURAL[kind]}, so {new} would be "
                       "ignored by the game. Add more in the editor first (Database, System 1).")
    for index in (1, 2):
        names = {}
        for kind, *numbers in pairs:
            names.setdefault((kind, numbers[index - 1]), 0)
            names[(kind, numbers[index - 1])] += 1
        for (kind, number), count in names.items():
            if count > 1:
                role = "old" if index == 1 else "new"
                out.append(f"{_label(kind, number)} appears {count} times as the {role} number; "
                           "each number can be moved once.")
    return out


def _editor_copies(walk: Walk, changes: list, warnings: list) -> list:
    """The editor's copies of changed route steps. A Switch ON / OFF step inside a Set Movement Route (205)
    is also written as a 505 line (`[step]`, the same code and parameters) after the 205: the Nth step is the
    record N + 1 places after the 205. The engine ignores the 505 lines, but the editor shows them, so they
    must change together with the step. A 505 that is not the copy of its step is left alone and warned about.
    A page's own movement has no 505 lines."""
    lists = {(l.file, l.path): l for l in walk.lists}
    out = []
    for c in changes:
        route_path = c.path[:-3]                      # ... (position of the 205, "parameters", 1, "list")
        if not c.where.startswith("step") or len(route_path) < 4 or route_path[-3:] != ("parameters", 1, "list"):
            continue
        position, step_number, slot = route_path[-4], c.path[-3], c.path[-1]
        route, owner = lists.get((c.file, route_path)), lists.get((c.file, route_path[:-4]))
        step = route.records[step_number] if route is not None and step_number < len(route.records) else None
        copy = None
        if owner is not None and step is not None:
            index = position + 1 + step_number
            if index < len(owner.records):
                copy = owner.records[index]
        if (copy is not None and copy.code == 505 and copy.params and isinstance(copy.params[0], dict)
                and copy.params[0].get("code") == step.code and copy.params[0].get("parameters") == step.parameters):
            out.append(Change(c.file, route_path[:-4] + (copy.index, "parameters", 0, "parameters", slot), c.label,
                              f"command {copy.index + 1}",
                              f"Movement Route (continued), the editor's copy of step {step_number + 1}",
                              c.kind, c.old, c.new))
        else:
            warnings.append(f"{c.file}, {c.label}, {c.where}: the editor's copy of this route step (command 505) "
                            "was not found where expected, so it was not planned. Open the event in the "
                            "editor and check the route after applying.")
    return out


def _slot_path(path: Path, slot: int) -> Path:
    return path + ("parameters", slot)


def _changes_of(result: ScanResult, kind: str, old: int, new: int) -> list:
    out = []
    for h in result.hits:
        for slot in h.slots:
            out.append(Change(h.file, _slot_path(h.path, slot), h.label, f"{'step' if h.step else 'command'} {h.index + 1}",
                              h.command + (" (first and last number of a range of one)" if len(h.slots) > 1 else ""),
                              kind, old, new))
    for c in result.conditions:
        out.append(Change(c.file, c.path, c.label, "condition", c.what, kind, old, new))
    return out


def _left_of(result: ScanResult, kind: str, old: int) -> list:
    """The uses that are not edited. Ranges are not here: they are split (`_splits`), or listed there."""
    out = []
    for t in result.scripts:
        out.append(Left("script", kind, old, t.file, t.label, f"{'step' if t.step else 'command'} {t.index + 1}",
                        t.snippet))
    for t in result.texts:
        out.append(Left("message", kind, old, t.file, t.label, f"command {t.index + 1}", t.snippet))
    for t in result.dynamic:
        out.append(Left("computed", kind, old, t.file, t.label, f"{'step' if t.step else 'command'} {t.index + 1}",
                        t.snippet))
    return out


def _blocking_uses(result: ScanResult, edited_ones_move: bool) -> str:
    """A short description of what makes a new number unusable, or "" when it is free."""
    parts = []
    if not edited_ones_move:
        if result.hits:
            parts.append(_n(len(result.hits), "command", "commands"))
        if result.conditions:
            parts.append(_n(len(result.conditions), "condition or trigger", "conditions or triggers"))
    if result.ranges and not edited_ones_move:
        parts.append(_n(len(result.ranges), "range that contains it", "ranges that contain it"))
    if result.scripts:
        parts.append(_n(len(result.scripts), "script", "scripts"))
    if result.texts:
        parts.append(_n(len(result.texts), "message", "messages"))
    return ", ".join(parts)


# --------------------------------------------------------------------------------------------
# splitting ranges
# --------------------------------------------------------------------------------------------

def _pieces(first: int, last: int, moves: dict) -> tuple:
    """The ranges that replace `first`..`last` when the numbers in `moves` ({old: new}) leave it: the IDs before,
    the new number alone, the IDs after, in the order of the old numbers."""
    out, start = [], first
    for old in sorted(moves):
        if old > start:
            out.append((start, old - 1))
        out.append((moves[old], moves[old]))
        start = old + 1
    if start <= last:
        out.append((start, last))
    return tuple(out)


def _splits(walk: Walk, pairs: tuple, scanned, changes: list):
    """(splits, patches, unsplit): for every Control Switches / Variables range that contains an old number, the
    pieces; for every command list that holds one, a `ListPatch` to the new list (with the number edits inside it
    already made). `unsplit` is [(range hit, kind, old)] for ranges whose list could not be rebuilt."""
    work: dict = {}
    for kind, old, new in pairs:
        for r in scanned(kind, old).ranges:
            entry = work.setdefault((r.file, r.path), [r, kind, {}])
            entry[2][old] = new
    if not work:
        return [], {}, []
    lists = {(l.file, l.path): l for l in walk.lists if l.kind == COMMANDS}
    by_list: dict = {}
    for (file, path), entry in work.items():
        by_list.setdefault((file, path[:-1]), []).append(entry)
    changes_in: dict = {}                                       # file -> its changes, in the order given
    for c in changes:
        changes_in.setdefault(c.file, []).append(c)
    splits, patches, unsplit = [], {}, []
    for (file, list_path), entries in sorted(by_list.items()):
        split_here = False
        current = lists.get((file, list_path))
        old_list = _list_of(current)
        if old_list is None:
            for r, kind, moves in entries:
                unsplit.extend((r, kind, old, "its command list cannot be rebuilt") for old in sorted(moves))
            continue
        new_list = copy.deepcopy(old_list)
        for c in changes_in.get(file, ()):
            if c.path[:len(list_path)] == list_path:
                _set_number(new_list, c.path[len(list_path):], c.old, c.new)
        for r, kind, moves in sorted(entries, key=lambda e: e[0].index, reverse=True):
            pieces = _pieces(r.first, r.last, moves)
            command = new_list[r.index]
            reason = _unsafe_to_split(command, pieces)
            if reason:
                unsplit.extend((r, kind, old, reason) for old in sorted(moves))
                continue
            first_slot, last_slot = r.slots
            replaced = []
            for a, b in pieces:
                part = copy.deepcopy(command)
                part["parameters"][first_slot], part["parameters"][last_slot] = a, b
                replaced.append(part)
            new_list[r.index:r.index + 1] = replaced
            copies = ()
            original = old_list[r.index]["parameters"]
            if r.code == 122 and original[3] == 1 and original[4] in moves_of(pairs, kind):
                copies = ((original[4], len(pieces) - 1),)
            split_here = True
            splits.append(Split(file, r.path, r.label, f"command {r.index + 1}", r.command, kind, r.first, r.last,
                                pieces, tuple(sorted(moves.items())), copies))
        if split_here:                                          # a list nothing splits stays as it is
            patches.setdefault(file, []).append(ListPatch(list_path, old_list, new_list))
    return (sorted(splits, key=lambda s: (s.file, s.path)),
            {file: tuple(items) for file, items in patches.items()}, unsplit)


def moves_of(pairs: tuple, kind: str) -> dict:
    return {old: new for k, old, new in pairs if k == kind}


def _unsafe_to_split(command: dict, pieces: tuple):
    """Why this command must stay one command, or None. Control Switches sets one value, so it can always be split.
    Control Variables reads its operand ONCE for the whole range: a random number or a script would be drawn or run
    once per piece instead, and a variable operand would be read again after earlier pieces changed it, if the
    pieces set that very variable."""
    if command["code"] != 122:
        return None
    parameters = command["parameters"]
    kind = parameters[3] if len(parameters) > 3 else None
    if kind in (0, 3):                                    # a constant, or game data (no variable changes it)
        return None
    if kind == 1 and len(parameters) > 4 and type(parameters[4]) is int:
        if any(a <= parameters[4] <= b for a, b in pieces):
            return "its operand is a variable that the range itself sets, and the operand is read once"
        return None
    if kind == 2:
        return "its random number is drawn once for the whole range"
    if kind == 4:
        return "its script is run once for the whole range"
    return "its operand is of a kind this tool does not know"


def _list_of(command_list):
    """The command list as the file has it (a list of dicts), or None if the records do not give all of it."""
    if command_list is None or command_list.size != len(command_list.records):
        return None
    out = []
    for position, record in enumerate(command_list.records):
        if record.index != position or not isinstance(record.source, dict):
            return None
        out.append(record.source)
    return out


def _set_number(value, path: Path, old: int, new: int) -> None:
    """Replace the whole number at `path` in `value`, which must be `old` (a mismatch is a bug in the plan)."""
    for step in path[:-1]:
        value = value[step]
    if not same_json(value[path[-1]], old):
        raise ValueError(f"internal error: expected {old} at {'/'.join(map(str, path))}, found {value[path[-1]]!r}")
    value[path[-1]] = new
