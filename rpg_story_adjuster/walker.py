"""Every command list of a project, found in already-parsed JSON. Pure: no disk.

The walker knows where MZ keeps event commands:
  Map###.json         events[].pages[].list   and   events[].pages[].moveRoute.list
  CommonEvents.json   [].list
  Troops.json         [].pages[].list
  Enemies.json        [].actions[]  (only the slots outside command lists: an action's switch condition)
  and, inside any command list, the route of every Set Movement Route command (205): parameters[1].list.

It reports what it cannot read as a `Problem` and goes on; one broken entry never hides the rest. It reads
and describes; it does not interpret (that is the table's job) and it never changes anything.

Note on 505: the engine has no handler for command 505 (the continuation lines of a movement route in the
editor); it runs the route from command 205's own parameters. The 505 records are walked like any other
record, and the route they mirror is walked from the 205 record.
"""
from __future__ import annotations

import re
from typing import Any

from rpg_story_adjuster.model import (COMMANDS, ROUTE, CommandList, Path, Problem, Record, Slot, Walk)

MOVE_ROUTE_CODE = 205
_MAP_FILE = re.compile(r"^Map\d+\.json$")


def is_map_file(name: str) -> bool:
    return bool(_MAP_FILE.match(name))


def walk_file(name: str, data: Any) -> Walk:
    """The lists of one parsed data file, chosen by its name. Other file names give an empty walk."""
    if is_map_file(name):
        return _walk_map(name, data)
    if name == "CommonEvents.json":
        return _walk_common_events(name, data)
    if name == "Troops.json":
        return _walk_troops(name, data)
    if name == "Enemies.json":
        return _walk_enemies(name, data)
    return Walk()


def walk_files(files: dict) -> Walk:
    """The lists of several files ({name: parsed JSON}), in file-name order, so the result is stable."""
    lists: list = []
    problems: list = []
    slots: list = []
    for name in sorted(files):
        w = walk_file(name, files[name])
        lists.extend(w.lists)
        problems.extend(w.problems)
        slots.extend(w.slots)
    return Walk(tuple(lists), tuple(problems), tuple(slots))


# --------------------------------------------------------------------------------------------
# One walker per file kind
# --------------------------------------------------------------------------------------------

_EVENT_CONDITIONS = (
    ("switch1Valid", "switch1Id", "switch", "page condition (switch 1)"),
    ("switch2Valid", "switch2Id", "switch", "page condition (switch 2)"),
    ("variableValid", "variableId", "variable", "page condition (variable is at least a value)"),
)
_TROOP_CONDITIONS = (("switchValid", "switchId", "switch", "page condition (switch)"),)
_TRIGGERS = {1: "autorun", 2: "parallel"}      # common event triggers that read a switch (0 = none)
_ACTION_SWITCH = 6                              # Enemy action condition type "Switch"


class _Collector:
    def __init__(self, file: str):
        self.file = file
        self.lists: list = []
        self.problems: list = []
        self.slots: list = []

    def problem(self, path: Path, message: str) -> None:
        self.problems.append(Problem(self.file, path, message))

    def result(self) -> Walk:
        return Walk(tuple(self.lists), tuple(self.problems), tuple(self.slots))

    def add_list(self, path: Path, kind: str, label: str, items: Any) -> None:
        """Read one list. A list that is not a list is a problem; an entry that is not a command is skipped
        with a problem; a movement route found inside a command list is walked after the list itself."""
        if not isinstance(items, list):
            self.problem(path, f"is not a list, so its commands were not read ({type(items).__name__})")
            return
        records = []
        routes = []
        for index, item in enumerate(items):
            record = None
            if type(item) is dict:
                # the shape of nearly every command: exactly code, indent and parameters (a route step: code and
                # parameters), all of the right kind. Checked here without the messages `_record` has to be ready for.
                code = item.get("code")
                params = item.get("parameters")
                if type(code) is int and type(params) is list:
                    if kind == COMMANDS:
                        indent = item.get("indent")
                        if len(item) == 3 and type(indent) is int:
                            record = Record(code, indent, params, index, path + (index,), (), item)
                    elif len(item) == 2:
                        record = Record(code, None, params, index, path + (index,), (), item)
            if record is None:
                record = self._record(path, index, item, kind)
                if record is None:
                    continue
            records.append(record)
            if kind == COMMANDS and record.code == MOVE_ROUTE_CODE:
                route = self._route_of(record)
                if route is not None:
                    routes.append((record, route))
        self.lists.append(CommandList(self.file, path, kind, label, tuple(records), len(items)))
        for record, route in routes:
            self.add_list(record.path + ("parameters", 1, "list"), ROUTE,
                          f"{label} · command {record.index + 1} (movement route)", route)

    def _record(self, list_path: Path, index: int, item: Any, kind: str) -> Record | None:
        path = list_path + (index,)
        if not isinstance(item, dict):
            self.problem(path, "is not a command, so it was skipped")
            return None
        code = item.get("code")
        if type(code) is not int:
            self.problem(path, "has no whole-number code, so it was skipped")
            return None
        params = item.get("parameters")
        if params is not None and not isinstance(params, list):
            self.problem(path, f"has parameters that are not a list (command {code}), so it was skipped")
            return None
        if kind == COMMANDS:
            indent = item.get("indent")
            if type(indent) is not int:
                self.problem(path, f"has no whole-number indent (command {code}), so it was skipped")
                return None
            if params is None:
                self.problem(path, f"has no parameters (command {code}), so it was skipped")
                return None
        else:
            indent = None
        extra = tuple((k, v) for k, v in item.items() if k not in ("code", "indent", "parameters"))
        return Record(code, indent, params, index, path, extra, item)

    def _route_of(self, record: Record) -> Any:
        """The list of route steps of a Set Movement Route command, or None when its shape is not that."""
        p = record.params
        if len(p) < 2 or not isinstance(p[1], dict):
            self.problem(record.path + ("parameters",),
                         "is a movement route command without a route, so its steps were not read")
            return None
        if "list" not in p[1]:
            self.problem(record.path + ("parameters", 1), "has a route without a list of steps, so none were read")
            return None
        return p[1]["list"]

    def add_slot(self, path: Path, label: str, kind: str, value: Any, what: str) -> None:
        """Record an ID that sits outside a command list. Anything but a whole number is a problem."""
        if type(value) is not int:
            self.problem(path, f"is not a whole number ({what}), so it was skipped")
            return
        self.slots.append(Slot(self.file, path, label, kind, value, what))

    def _conditions(self, path: Path, label: str, conditions: Any, fields: tuple) -> None:
        """`fields` are (valid flag, ID field, kind, what). An ID counts only when its flag is switched on:
        the engine ignores the leftover ID of a condition that is off."""
        if conditions is None:
            return                                           # a page without conditions has none
        if not isinstance(conditions, dict):
            self.problem(path, "has conditions that are not an object, so they were not read")
            return
        for flag, field_name, kind, what in fields:
            if conditions.get(flag) is True and field_name in conditions:
                self.add_slot(path + (field_name,), label, kind, conditions[field_name], what)

    def _event_pages(self, path: Path, label: str, pages: Any, with_route: bool) -> None:
        if not isinstance(pages, list):
            self.problem(path, "has pages that are not a list, so they were not read")
            return
        for number, page in enumerate(pages):
            page_path = path + (number,)
            page_label = f"{label} · page {number + 1}"
            if not isinstance(page, dict):
                self.problem(page_path, "is not a page, so it was skipped")
                continue
            fields = _EVENT_CONDITIONS if with_route else _TROOP_CONDITIONS
            self._conditions(page_path + ("conditions",), page_label, page.get("conditions"), fields)
            if "list" in page:
                self.add_list(page_path + ("list",), COMMANDS, page_label, page["list"])
            else:
                self.problem(page_path, "has no command list, so nothing was read")
            if with_route:
                route = page.get("moveRoute")
                if isinstance(route, dict) and "list" in route:
                    self.add_list(page_path + ("moveRoute", "list"), ROUTE,
                                  f"{page_label} (autonomous movement)", route["list"])


def _entries(c: _Collector, data: Any, what: str, prefix: Path = ()):
    """The (position, entry) pairs of a list that has null in position 0, as MZ writes it."""
    if not isinstance(data, list):
        c.problem(prefix, f"is not a list of {what}, so nothing was read")
        return
    for position, entry in enumerate(data):
        if entry is None:
            continue
        if not isinstance(entry, dict):
            c.problem(prefix + (position,), f"is not an entry of {what}, so it was skipped")
            continue
        yield position, entry


def _walk_map(name: str, data: Any) -> Walk:
    c = _Collector(name)
    if not isinstance(data, dict):
        c.problem((), "is not a map, so nothing was read")
        return c.result()
    events = data.get("events")
    if events is None:
        return c.result()
    for position, event in _entries(c, events, "events", ("events",)):
        label = f"{name} · event {event.get('id', position)}"
        if event.get("name"):
            label += f" ({event['name']})"
        c._event_pages(("events", position, "pages"), label, event.get("pages", []), with_route=True)
    return c.result()


def _walk_common_events(name: str, data: Any) -> Walk:
    c = _Collector(name)
    for position, entry in _entries(c, data, "common events"):
        label = f"{name} · common event {entry.get('id', position)}"
        if entry.get("name"):
            label += f" ({entry['name']})"
        raw_trigger = entry.get("trigger")
        if raw_trigger is not None and type(raw_trigger) is not int:
            c.problem((position, "trigger"), "is not a whole number, so the trigger switch was not read")
        trigger = _TRIGGERS.get(raw_trigger) if type(raw_trigger) is int else None
        if trigger and "switchId" in entry:
            c.add_slot((position, "switchId"), label, "switch", entry["switchId"], f"common event trigger ({trigger})")
        if "list" in entry:
            c.add_list((position, "list"), COMMANDS, label, entry["list"])
        else:
            c.problem((position,), "has no command list, so nothing was read")
    return c.result()


def _walk_troops(name: str, data: Any) -> Walk:
    c = _Collector(name)
    for position, entry in _entries(c, data, "troops"):
        label = f"{name} · troop {entry.get('id', position)}"
        if entry.get("name"):
            label += f" ({entry['name']})"
        c._event_pages((position, "pages"), label, entry.get("pages", []), with_route=False)
    return c.result()


def _walk_enemies(name: str, data: Any) -> Walk:
    c = _Collector(name)
    for position, entry in _entries(c, data, "enemies"):
        label = f"{name} · enemy {entry.get('id', position)}"
        if entry.get("name"):
            label += f" ({entry['name']})"
        actions = entry.get("actions", [])
        if not isinstance(actions, list):
            c.problem((position, "actions"), "is not a list, so the actions were not read")
            continue
        for number, action in enumerate(actions):
            if not isinstance(action, dict):
                c.problem((position, "actions", number), "is not an action, so it was skipped")
            elif action.get("conditionType") == _ACTION_SWITCH:
                c.add_slot((position, "actions", number, "conditionParam1"), f"{label} · action {number + 1}",
                           "switch", action.get("conditionParam1"), "action condition (switch)")
    return c.result()
