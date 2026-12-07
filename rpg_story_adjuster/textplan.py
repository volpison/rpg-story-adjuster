"""Plan what applying edited text files would change. Read-only: it reads text files and a project, never writes.

`make_text_plan(project, paths)` is the second half of the road from text back to a game (the first half is
`parser.py`). It answers, before anything is written: *can these texts be applied to this project, and which
command lists would they change?* Every step is a refusal that says what to do, and a refusal stops the plan:
there is no partial plan.

  1. Every text file is read and parsed (`checktext.read_text_file`). A mistake in any of them is reported at its
     line and column and nothing else is looked at.
  2. Each text names one data file. It must be a file of the project that has events, and named once.
  3. **Base check.** The text must say which event logic it was printed from (`#! base`), and the project's
     command lists in that file must still be exactly those (`fingerprint.py`). Otherwise the text is old: what
     looks like an edit of the text could be a change the project got since, and applying it would undo that
     change. The file is refused and the person prints it again.
  4. **Match.** Each list of the text is found in the project by file, event (or common event or troop) ID and
     page. One that is not there is refused (this version edits inside existing lists only), and so is a heading
     whose name differs from the project's (names are labels, not part of the list). Events and pages the text
     leaves out are not touched, and never deleted.
  5. **Dirty lists.** A list is changed when its records differ from the project's (`same_json`: value, JSON type
     and key order). Only those are planned; a text that says what the project already has changes nothing.
  6. **Dry run.** The new bytes of every changed file are made in memory with `patch_lists`, which proves that
     nothing outside the replaced lists changes. A file the strict reader or the patch refuses is refused here,
     not at apply time.
  7. **Preview.** Per changed list, the lines added and removed, in the printer's own words. Warnings (a switch
     or variable above the game's limit, a call to a common event that is not there) never block.

The plan carries what `apply-text` needs: the checksum of each file it was made from and the patches.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .checktext import find_files, read_text_file
from .commands import table
from .fingerprint import lists_fingerprint
from .model import COMMANDS
from .patch import ListPatch, PatchError, patch_lists, same_json
from .span import SpanParseError, parse_with_spans
from .printer import list_owner, print_list
from .project import data_folder, event_file_names, system_limits
from .walker import is_map_file, walk_file

REFUSALS_SHOWN = 8               # refusals listed before "... and N more" (a whole folder can fail the same way)
PREVIEW_LINES = 40              # the lines of one list's preview shown before "... and N more"
_SWITCH_KINDS = {"switch": "switch", "switch_range": "switch", "variable": "variable", "variable_range": "variable"}


@dataclass(frozen=True)
class ListChange:
    """One command list that the text changes."""
    file: str                   # the data file, "Map014.json"
    label: str                  # "Map014.json · event 3 (Innkeeper) · page 1", for people
    path: tuple                 # where the list sits in its file
    old: list                   # the project's list, as the file has it
    new: list                   # the list the text says
    diff: tuple                 # preview lines: "- removed", "+ added", "  context", "..." between groups
    added: int
    removed: int
    warnings: tuple = ()
    key: tuple = ()             # (owner ID, page): where the text's own list is found again in a print


@dataclass(frozen=True)
class TextPlan:
    """What the texts would change, or why they cannot be applied."""
    changes: tuple = ()
    refusals: tuple = ()        # sentences, each saying what to do; any one of them means "cannot be applied"
    files: tuple = ()           # the data files the texts name
    lists: int = 0              # command lists read from the texts
    signatures: dict = field(default_factory=dict)      # data file -> sha256 of the bytes the plan was made from
    patches: dict = field(default_factory=dict)         # data file -> tuple of ListPatch, only for changed files

    @property
    def ok(self) -> bool:
        return not self.refusals

    @property
    def nothing_to_change(self) -> bool:
        return self.ok and not self.changes


def make_text_plan(project: Path, paths) -> TextPlan:
    """Plan applying the `.rpgsa` files at `paths` (files, or folders of them) to `project`. Reads only.
    Raises `ProjectError` for a folder that is not a project and `TextCheckError` for a path that is not there."""
    data = data_folder(Path(project))
    texts = find_files(paths)
    parsed, refusals = [], []
    for path in texts:
        found, error = read_text_file(path)
        if found is None:
            refusals.append(error)
        else:
            parsed.append((path, found))
    if refusals:
        return TextPlan(refusals=tuple(refusals))
    by_file: dict = {}
    for path, found in parsed:
        if found.name in by_file:
            refusals.append(f"{path} and {by_file[found.name][0]} both hold {found.name}. Give each data file once "
                            "(two texts for one file could contradict each other).")
        else:
            by_file[found.name] = (path, found)
    if refusals:
        return TextPlan(refusals=tuple(refusals))
    editable = {n for n in event_file_names(data) if is_map_file(n) or n in ("CommonEvents.json", "Troops.json")}
    limits = system_limits(data)
    common_ids = _common_event_ids(data)
    changes, signatures, patches = [], {}, {}
    for name in sorted(by_file):
        path, found = by_file[name]
        if name not in editable:
            refusals.append(f"{path}: the project has no {name} with events to change. Print the project again and "
                            "check which file the text came from.")
            continue
        one = _plan_file(data, name, path, found, limits, common_ids)
        refusals.extend(one.refusals)
        changes.extend(one.changes)
        if one.refusals:
            continue
        signatures[name] = one.signature
        if one.patches:
            patches[name] = one.patches
    if refusals:                                # no partial plan: a refused plan carries nothing to apply
        return TextPlan(refusals=tuple(refusals))
    return TextPlan(tuple(changes), tuple(refusals), tuple(sorted(by_file)),
                    sum(len(f.lists) for _, f in by_file.values()), signatures, patches)


@dataclass
class _File:
    refusals: list = field(default_factory=list)
    changes: list = field(default_factory=list)
    signature: str = ""
    patches: tuple = ()


def _plan_file(data: Path, name: str, path: Path, found, limits: dict, common_ids) -> _File:
    one = _File()
    try:
        raw = (data / name).read_bytes()
        value = json.loads(raw.decode("utf-8-sig"))
    except OSError as e:
        one.refusals.append(f"{name} cannot be read ({e.strerror or e}), so {path} was not looked at. Close the "
                            "program that has it open and try again.")
        return one
    except ValueError as e:
        one.refusals.append(f"{name} is not valid JSON ({e}), so {path} cannot be applied to it.")
        return one
    one.signature = hashlib.sha256(raw).hexdigest()
    if found.base is None:
        one.refusals.append(f"{path} has no `#! base` line, so the tool cannot tell whether {name} has changed since "
                            "the text was printed. Print the file again and redo your edit in the new text.")
        return one
    if found.base != lists_fingerprint(name, value):
        one.refusals.append(f"{name} has changed since {path} was printed: its events are not the ones the text was "
                            "made from (the RPG Maker editor, or a renumbering with `apply`, saved a change). Applying "
                            "the text would undo that change. Print the file again, and carry your edits over to "
                            "the new text (a text compare tool such as the one in VS Code helps).")
        return one
    index = _index(name, value)
    dirty = []                                  # (cl, ParsedList)
    renamed = set()                             # owners whose name was already reported (once per event)
    for pl in found.lists:
        where = f"{path}:{pl.line}"
        options = index.get((pl.owner_id, pl.page), [])
        if not options:
            if any(key[0] == pl.owner_id for key in index):
                what = f"{pl.owner} {pl.owner_id} of {name} has no page {pl.page}"
            else:
                what = f"{name} has no {pl.owner} {pl.owner_id}"
            one.refusals.append(f"{where}: {what}. This version changes the commands inside existing events and pages; "
                                "it cannot add one. Remove it from the text.")
            continue
        if len(options) > 1:
            one.refusals.append(f"{where}: {name} has more than one {pl.owner} {pl.owner_id}"
                                f"{'' if pl.page is None else f' page {pl.page}'}, so the tool cannot tell which one "
                                "the text means. Nothing can be applied to it.")
            continue
        cl = options[0]
        _, project_name, _ = list_owner(name, value, cl)
        if pl.owner_name != project_name:
            if pl.owner_id not in renamed:
                renamed.add(pl.owner_id)
                one.refusals.append(f"{where}: this {pl.owner} is called {_quoted(project_name)} in the project, and "
                                    f"{_quoted(pl.owner_name)} in the text. This version does not rename; write the name "
                                    "as the project has it.")
            continue
        if not same_json(_value_at(value, cl.path), pl.records):
            dirty.append((cl, pl))
    if one.refusals:
        return one
    try:
        parse_with_spans(raw)                   # the reader that will patch the file, also when nothing changes
    except SpanParseError as e:
        one.refusals.append(f"{name} cannot be read strictly ({e}), so {path} cannot be applied to it.")
        return one
    if not dirty:
        return one
    new_value = copy.deepcopy(value)
    for cl, pl in dirty:
        _set_at(new_value, cl.path, pl.records)
    new_lists = {c.path: c for c in walk_file(name, new_value).lists if c.kind == COMMANDS}
    patches = tuple(ListPatch(cl.path, _value_at(value, cl.path), pl.records) for cl, pl in dirty)
    try:
        patch_lists(raw, patches)
    except PatchError as e:
        one.refusals.append(f"{name}: {e}")
        return one
    for cl, pl in dirty:
        old_lines = print_list(value, cl)
        new_lines = print_list(new_value, new_lists[cl.path])
        diff, added, removed = _diff(old_lines, new_lines)
        old = _value_at(value, cl.path)
        one.changes.append(ListChange(name, cl.label, cl.path, old, pl.records, diff, added, removed,
                                      _warnings(old, pl.records, limits, common_ids), (pl.owner_id, pl.page)))
    one.patches = patches
    return one


def _index(name: str, value) -> dict:
    """{(id, page): [command lists]} of the project's file; a common event has page None."""
    index: dict = {}
    for cl in walk_file(name, value).lists:
        if cl.kind == COMMANDS:
            owner_id, _, page = list_owner(name, value, cl)
            index.setdefault((owner_id, page), []).append(cl)
    return index


def _value_at(value, path):
    for step in path:
        value = value[step]
    return value


def _set_at(value, path, new) -> None:
    for step in path[:-1]:
        value = value[step]
    value[path[-1]] = new


def _quoted(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


# --------------------------------------------------------------------------------------------
# The preview
# --------------------------------------------------------------------------------------------

def _diff(old: list, new: list) -> tuple:
    """(preview lines, added, removed) of two lists of printed lines. Two lines of context around each change."""
    shown, added, removed = [], 0, 0
    for line in difflib.unified_diff(old, new, lineterm="", n=2):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            if shown:
                shown.append("...")
            continue
        added += line.startswith("+")
        removed += line.startswith("-")
        shown.append(line[0] + " " + line[1:])
    return tuple(shown), added, removed


# --------------------------------------------------------------------------------------------
# Warnings: things that are probably not what was meant, but that the tool cannot call wrong
# --------------------------------------------------------------------------------------------

def _common_event_ids(data: Path):
    """The IDs of the project's common events, or None when they cannot be read (then nothing is said about them)."""
    try:
        value = json.loads((data / "CommonEvents.json").read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(value, list):
        return None
    return {e.get("id", i) for i, e in enumerate(value) if isinstance(e, dict) and type(e.get("id", i)) is int}


def _warnings(old: list, new: list, limits: dict, common_ids) -> tuple:
    """What the new list holds that the old one did not: a number past the game's last switch or variable, or a
    call to a common event the project does not have. Only what is *new*, so an old oddity is not repeated."""
    before = _uses(old, limits, common_ids)
    return tuple(sorted(use for use in _uses(new, limits, common_ids) if use not in before))


def _uses(records: list, limits: dict, common_ids) -> set:
    found = set()
    for record in records:
        if not isinstance(record, dict) or type(record.get("code")) is not int:
            continue
        params = record.get("parameters")
        if record["code"] == 117 and common_ids is not None and isinstance(params, list) and params \
                and type(params[0]) is int and params[0] not in common_ids:
            found.add(f"calls common event {params[0]}, which the project does not have.")
        numbers = []                            # (kind, number) of every switch or variable slot of the command
        if table.coverage_of(record["code"]) == "table":
            for role in table.get(record["code"]).roles(params):
                kind = _SWITCH_KINDS.get(role.kind)
                if kind is not None:
                    numbers += [(kind, params[slot]) for slot in (role.index, role.end_index) if slot is not None]
        for step in _route_steps(record["code"], params):       # Switch ON / OFF steps of a movement route
            held = table.route_step(step.get("code")) if type(step.get("code")) is int else None
            sub = step.get("parameters")
            if held and held[1].kind == "switch" and isinstance(sub, list) and sub:
                numbers.append(("switch", sub[0]))
        for kind, number in numbers:
            last = limits.get(kind)
            if type(number) is int and last is not None and number > last:
                found.add(f"uses {kind} {number}, but the game's last {kind} is {last} (the engine ignores it).")
    return found


def _route_steps(code: int, params) -> list:
    """The movement route steps (dicts) a command holds: Set Movement Route (205) holds a whole route, each
    step line (505) holds one."""
    if not isinstance(params, list):
        return []
    if code == 205 and len(params) > 1 and isinstance(params[1], dict) and isinstance(params[1].get("list"), list):
        steps = params[1]["list"]
    elif code == 505 and params:
        steps = [params[0]]
    else:
        return []
    return [step for step in steps if isinstance(step, dict)]
