"""The round-trip gates, run on a whole project (read-only).

`check_project(folder)` reads every event file once, as bytes, and for every command list proves:

  R1  the compact serialisation of the list (MZ's layout) equals the bytes the file holds for it;
  R2  `lower(lift(list))` equals the list as the file's JSON holds it, strictly (value, kind, key order),
      which also catches a command the walker skipped;
  R2b replacing the list by its own lowered form (`ListPatch`) leaves the file's bytes identical.

Movement route lists get R1 only. These are the contracts of docs/technical/pipeline.md; the same function
runs on the committed corpus in CI and, for the project's author, on a whole real project from the command
line (`check`), where the maps hold game text that is not committed.

The report also says what was kept raw (lists and commands the block rules do not describe: still exact, but
not understood) and which block shapes the project contained, so "all gates pass" can be read together with
"and the rules for Loop were never exercised here".
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster import blocks
from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import COMMANDS, Problem
from rpg_story_adjuster.patch import ListPatch, PatchError, patch_lists, same_json
from rpg_story_adjuster.project import data_folder, event_file_names
from rpg_story_adjuster.span import SpanParseError, parse_with_spans
from rpg_story_adjuster.walker import walk_files

R1, R2, R2B = "R1", "R2", "R2b"
GATES = {
    R1: "each list is written the way the game writes it",
    R2: "each command list becomes blocks and goes back exactly",
    R2B: "replacing a list by itself leaves the file's bytes unchanged",
}

# What a project can show of the block rules, in the words of the editor. A rule never seen is not a rule
# that failed; the report lists these so the reader knows what the gates did not exercise.
SHAPES = (
    "Conditional Branch", "Conditional Branch with Else", "Loop", "Show Choices", "Show Choices with When Cancel",
    "Battle Processing with If Win", "Battle Processing with If Escape", "Battle Processing with If Lose",
    "Show Text lines", "Comment lines", "Script lines", "Plugin Command lines", "Movement Route lines",
    "Shop Processing lines", "Scrolling Text lines", "Folded block (extra key)",
)
_CONTINUATION_NAMES = {101: "Show Text lines", 105: "Scrolling Text lines", 108: "Comment lines",
                       355: "Script lines", 357: "Plugin Command lines", 205: "Movement Route lines",
                       302: "Shop Processing lines"}


@dataclass(frozen=True)
class Failure:
    gate: str
    file: str
    where: str          # a label for people ("Map001.json · event 3 · page 1")
    detail: str


@dataclass(frozen=True)
class CheckReport:
    files: int = 0
    command_lists: int = 0
    route_lists: int = 0
    commands: int = 0
    failures: tuple = ()                                    # of Failure
    problems: tuple = ()                                    # of Problem: files or records that could not be read
    raw_lists: tuple = ()                                   # labels of lists kept raw
    raw_commands: dict = field(default_factory=dict)        # code -> how many commands the table does not know
    seen: dict = field(default_factory=dict)                # shape name -> how many

    @property
    def ok(self) -> bool:
        return not self.failures and not self.problems

    def failed(self, gate: str) -> int:
        return sum(1 for f in self.failures if f.gate == gate)

    @property
    def not_seen(self) -> tuple:
        return tuple(name for name in SHAPES if name not in self.seen)


def check_project(project: Path) -> CheckReport:
    """Run the gates on the project at `project` (its data folder, or the folder that holds it). Reads only."""
    folder = data_folder(project)
    values, raws, problems = {}, {}, []
    for name in event_file_names(folder):
        try:
            raw = (folder / name).read_bytes()
        except OSError as e:
            problems.append(Problem(name, (), f"could not be opened ({e.strerror or e}), so it was not checked"))
            continue
        containers: dict = {}
        try:
            values[name], _ = parse_with_spans(raw, containers)
        except SpanParseError as e:
            problems.append(Problem(name, (), f"cannot be read exactly ({e}), so it was not checked"))
            continue
        raws[name] = (raw, containers)
    walk = walk_files(values)
    problems += list(walk.problems)

    failures: list = []
    raw_lists: list = []
    raw_commands: dict = {}
    seen: dict = {}
    identity: dict = {}                                     # file -> [ListPatch] for R2b
    commands = command_lists = route_lists = 0
    for cl in walk.lists:
        value = values[cl.file]
        for step in cl.path:
            value = value[step]
        raw, containers = raws[cl.file]
        span = containers[cl.path]
        if raw[span.start:span.end] != json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"):
            failures.append(Failure(R1, cl.file, cl.label, "the list is not in the layout the game writes; "
                                    "editing it would rewrite that list compactly"))
        if cl.kind != COMMANDS:
            route_lists += 1
            continue
        command_lists += 1
        commands += len(cl.records)
        lifted = blocks.lift(cl.records)
        lowered = blocks.lower(lifted)
        if not same_json(lowered, value):
            detail = ("a command was skipped when reading (see the problems)" if len(value) != len(cl.records)
                      else "the blocks do not give back what the file holds")
            failures.append(Failure(R2, cl.file, cl.label, detail))
        else:
            identity.setdefault(cl.file, []).append(ListPatch(cl.path, value, lowered))
        if lifted.raw:
            raw_lists.append(cl.label)
        else:
            _count(lifted.nodes, seen, raw_commands)
    for name, patches in sorted(identity.items()):
        raw = raws[name][0]
        try:
            same = patch_lists(raw, patches) == raw
            detail = "" if same else "replacing the lists by themselves changed the file"
        except PatchError as e:
            detail = str(e)
        if detail:
            failures.append(Failure(R2B, name, name, detail))
    return CheckReport(len(values), command_lists, route_lists, commands, tuple(failures), tuple(problems),
                       tuple(raw_lists), dict(sorted(raw_commands.items())), dict(seen))


def _count(nodes, seen: dict, raw_commands: dict) -> None:
    def add(name: str) -> None:
        seen[name] = seen.get(name, 0) + 1

    for node in nodes:
        if isinstance(node, blocks.Raw):
            raw_commands[node.code] = raw_commands.get(node.code, 0) + 1
            continue
        if node.extra:
            add("Folded block (extra key)")
        if isinstance(node, blocks.Command):
            if node.continuation and node.code in _CONTINUATION_NAMES:
                add(_CONTINUATION_NAMES[node.code])
            continue
        codes = [s.code for s in node.sections]
        if node.code == 111:
            add("Conditional Branch with Else" if 411 in codes else "Conditional Branch")
        elif node.code == 112:
            add("Loop")
        elif node.code == 102:
            add("Show Choices")
            if 403 in codes:
                add("Show Choices with When Cancel")
        elif node.code == 301:
            add("Battle Processing with If Win")
            if 602 in codes:
                add("Battle Processing with If Escape")
            if 603 in codes:
                add("Battle Processing with If Lose")
        _count(node.head, seen, raw_commands)
        for section in node.sections:
            if section.extra:
                add("Folded block (extra key)")
            _count(section.body, seen, raw_commands)
