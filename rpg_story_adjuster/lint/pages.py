"""The pages (and autorun or parallel common events) that the engine may run by itself, with their conditions."""
from __future__ import annotations

from dataclasses import dataclass

from rpg_story_adjuster.lint.codes import AUTORUN, COMMON_AUTORUN, COMMON_PARALLEL, PARALLEL
from rpg_story_adjuster.lint.pictures import _Reach
from rpg_story_adjuster.lint.scripts import _START_EVENT, _script_text
from rpg_story_adjuster.model import CommandList


@dataclass
class _Page:
    """A page (or common event) that the engine may run by itself, with what it needs and what it does."""
    cl: CommandList
    trigger: int                # AUTORUN or PARALLEL; map pages of the other triggers are kept as later pages
    switches: tuple             # the switch numbers its conditions need
    variable: int | None        # the variable its condition reads, if any
    self_switch: bool
    has_item_or_actor: bool
    extra: tuple                # (key, words) for every condition: the key to compare, the words for the message
    event_key: tuple            # (file, event position); common events have their own key each
    order: int                  # page number within the event (0-based)
    records: tuple = ()         # what the page can do: its own records and those of the common events it calls
    started: tuple = ()         # records of the events of the same map that a script of the page starts
    started_ids: tuple = ()     # their numbers
    sure_ids: frozenset | None = None   # filled by _sure_ids
    self_letter: str | None = None   # the self switch its condition needs
    later_needs: tuple = ()     # for each later page of the same event: the keys of its conditions (it wins when
                                # all of them hold, so a page that makes them hold hands the event over to it)

    @property
    def is_common(self) -> bool:
        return self.event_key[0] == "CommonEvents.json"

    @property
    def keys(self) -> frozenset:
        return frozenset(key for key, _ in self.extra)

    @property
    def words(self) -> list:
        return [text for _, text in self.extra]


def _pages(files: dict, by_path: dict, reach: _Reach) -> list:
    pages: list = []
    for name in sorted(files):
        data = files[name]
        if name == "CommonEvents.json" and isinstance(data, list):
            pages.extend(_common_pages(name, data, by_path))
        elif name.startswith("Map") and isinstance(data, dict) and isinstance(data.get("events"), list):
            pages.extend(_map_pages(name, data["events"], by_path))
    for page in pages:
        page.records = reach.of(page.cl)
        if page.is_common or page.trigger not in (AUTORUN, PARALLEL):
            continue
        ids = sorted({int(m.group(1)) for record in page.records
                      for m in _START_EVENT.finditer(_script_text(record))})
        for number in ids:
            records = _event_records(files[page.cl.file], page.cl.file, number, by_path, reach)
            if records:
                page.started += records
                page.started_ids += (number,)
    return pages


def _event_records(data: dict, name: str, number: int, by_path: dict, reach: _Reach) -> tuple:
    """Everything the pages of event `number` of a map can do (an event's number is its place in the list)."""
    events = data["events"]
    event = events[number] if 0 <= number < len(events) else None
    if not isinstance(event, dict) or not isinstance(event.get("pages"), list):
        return ()
    pages = event["pages"]
    needs = [frozenset(key for key, _ in _conditions(q["conditions"])[4])
             if isinstance(q, dict) and isinstance(q.get("conditions"), dict) else frozenset() for q in pages]
    records: tuple = ()
    for n in range(len(pages)):
        if any(all(_implied(key, needs[n]) for key in later) for later in needs[n + 1:]):
            continue                             # a later page holds whenever this one does: it never runs
        cl = by_path.get((name, ("events", number, "pages", n, "list")))
        if cl is not None:
            records += tuple(reach.of(cl))
    return records


def _common_pages(name: str, data: list, by_path: dict):
    for position, entry in enumerate(data):
        if not isinstance(entry, dict) or entry.get("trigger") not in (COMMON_AUTORUN, COMMON_PARALLEL):
            continue
        cl = by_path.get((name, (position, "list")))
        switch = entry.get("switchId")
        if cl is None or type(switch) is not int:
            continue
        kind = AUTORUN if entry["trigger"] == COMMON_AUTORUN else PARALLEL
        yield _Page(cl, kind, (switch,), None, False, False, ((("switch", switch), f"switch {switch} is on"),),
                    (name, position), 0)


def _map_pages(name: str, events: list, by_path: dict):
    for position, event in enumerate(events):
        if not isinstance(event, dict) or not isinstance(event.get("pages"), list):
            continue
        pages = event["pages"]
        needs = [frozenset(key for key, _ in _conditions(q["conditions"])[4])
                 if isinstance(q, dict) and isinstance(q.get("conditions"), dict) else frozenset() for q in pages]
        for number, page in enumerate(pages):
            if not isinstance(page, dict) or type(page.get("trigger")) is not int:
                continue                         # every page is kept: a page of any trigger can be the cleanup
            cl = by_path.get((name, ("events", position, "pages", number, "list")))
            conditions = page.get("conditions")
            if cl is None or not isinstance(conditions, dict):
                continue
            found = _page_of(cl, page["trigger"], conditions, (name, position), number)
            found.later_needs = tuple(needs[number + 1:])
            yield found


def _page_of(cl: CommandList, trigger: int, c: dict, event_key: tuple, number: int) -> _Page:
    switches, variable, self_switch, item_or_actor, extra = _conditions(c)
    page = _Page(cl, trigger, tuple(switches), variable, self_switch, item_or_actor, tuple(extra), event_key, number)
    page.self_letter = next((key[1] for key, _ in extra if key[0] == "self"), None)
    return page


def _conditions(c: dict) -> tuple:
    """What a page's `conditions` ask for: switches, variable, self switch, item or actor, and (key, words) pairs."""
    switches, extra = [], []
    for flag, field_name in (("switch1Valid", "switch1Id"), ("switch2Valid", "switch2Id")):
        if c.get(flag) is True and type(c.get(field_name)) is int:
            switches.append(c[field_name])
            extra.append((("switch", c[field_name]), f"switch {c[field_name]} is on"))
    # Values become parts of dictionary keys, so only plain numbers and letters are taken; a condition with a
    # value of another shape (a file that was not written by the editor) is left out, never a crash.
    variable = None
    value = c.get("variableValue")
    if c.get("variableValid") is True and type(c.get("variableId")) is int and (value is None or type(value) is int):
        variable = c["variableId"]
        extra.append((("variable", variable, value), f"variable {variable} is at least {value}"))
    letter = c.get("selfSwitchCh")
    self_switch = c.get("selfSwitchValid") is True and isinstance(letter, str)
    if self_switch:
        extra.append((("self", letter), f"self switch {letter} is on"))
    item_or_actor = c.get("itemValid") is True or c.get("actorValid") is True
    if c.get("itemValid") is True and type(c.get("itemId")) is int:
        extra.append((("item", c["itemId"]), "the party has an item"))
    if c.get("actorValid") is True and type(c.get("actorId")) is int:
        extra.append((("actor", c["actorId"]), "an actor is in the party"))
    return switches, variable, self_switch, item_or_actor, extra


def _implied(key: tuple, held: frozenset) -> bool:
    """Does a page that needs `held` already satisfy this condition? A variable condition is satisfied by the same
    variable with a threshold that is as high or higher."""
    if key in held:
        return True
    if key[0] == "variable":
        return any(k[0] == "variable" and k[1] == key[1] and (k[2] or 0) >= (key[2] or 0) for k in held)
    return False


def _shadowed(page: _Page) -> bool:
    """Is there a later page of the event that holds whenever this one does (it needs nothing more)? The engine runs
    the last page that holds, so this one never starts."""
    return any(all(_implied(key, page.keys) for key in needs) for needs in page.later_needs)
