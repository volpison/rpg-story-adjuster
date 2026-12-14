"""The scanner as it was before the per-list index (a frozen copy), kept as the reference the new one is
compared with. It reads the same command table; only the way it walks differs. Do not change it: a change of
behaviour belongs in `rpg_story_adjuster.scan` and, if intended, here too, in its own pull request."""
from __future__ import annotations

from rpg_story_adjuster import strings
from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import COMMANDS, Walk
from rpg_story_adjuster.scan import (SWITCH, VARIABLE, Coverage, Hit, RangeHit, ScanResult, SlotHit, TextHit)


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
