"""Story lint: things in the event logic that are probably forgotten, found without running the game.

Read-only and pure: it takes the parsed files and their walk (as `explore` does) and returns findings. It never
changes anything and never claims a bug: a finding is "look here", and the report says what it could not look at
(plugin commands, scripts that compute a picture number), so that "no finding" never means "not looked at".

Four rules, two about pictures and two about pages that keep running:

* `picture-never-erased`   a picture number is shown somewhere and nothing in the project erases it.
* `pictures-partly-erased` one list shows several pictures and erases some of them, but not all: the classic
                           "delete all pictures" list that stops one short. A picture erased by a common event the
                           list calls counts as erased.
* `autorun-never-ends`     an autorun page (or autorun common event) with nothing in it that can make its own
                           conditions false: the game stops at it.
* `switch-left-on`         a parallel or autorun page needs a switch that it never turns off, while a later page of
                           the same event turns that switch off, but only under a stricter condition (for example a
                           variable value): while that condition is not met, the switch stays on.

The rules read the command codes of the standard engine (Show Picture 231, Erase Picture 235, Control Switches 121,
Control Self Switch 123, Control Variables 122, Erase Event 214, Transfer Player 201, Game Over 353, Return to Title
354, Common Event 117 and the script lines 355 / 655). Nothing here is guessed from names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rpg_story_adjuster.model import COMMANDS, CommandList, Record, Walk

SHOW_PICTURE, ERASE_PICTURE = 231, 235
CONTROL_SWITCHES, CONTROL_VARIABLES, CONTROL_SELF_SWITCH = 121, 122, 123
ERASE_EVENT, TRANSFER_PLAYER, GAME_OVER, RETURN_TO_TITLE = 214, 201, 353, 354
COMMON_EVENT, SCRIPT, SCRIPT_MORE, PLUGIN_COMMAND = 117, 355, 655, 357
AUTORUN, PARALLEL = 3, 4                                  # the trigger numbers of an event page
COMMON_AUTORUN, COMMON_PARALLEL = 1, 2                    # the trigger numbers of a common event
CHANGE_ITEMS, CHANGE_PARTY_MEMBER = 126, 129
BREAK_LOOP, EXIT_EVENT, JUMP_TO_LABEL = 113, 115, 119   # commands after which the next lines may not run

RULES = {
    "picture-never-erased": "a picture is shown, and nothing in the project erases it",
    "pictures-partly-erased": "a list shows several pictures and erases some of them, but not all",
    "autorun-never-ends": "an autorun page with nothing that can end it",
    "switch-left-on": "a page keeps a switch on that only a later, stricter page turns off",
}

_NOT_CODE = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`", re.DOTALL)


def _script_text(record: Record) -> str:
    """The code of a Script line, without comments and without the inside of strings (a call that is written in
    a comment or in a text is not executed)."""
    if record.code in (SCRIPT, SCRIPT_MORE) and record.params and isinstance(record.params[0], str):
        return _NOT_CODE.sub(" ", record.params[0])
    return ""


_ERASE_CALL = re.compile(r"erasePicture\s*\(\s*([^)]*?)\s*\)")
_WRITTEN_NUMBER = re.compile(r"[0-9]{1,9}")              # ASCII digits, a sane length: "²" fails int(), and so does
                                                         # a text of 5000 digits; those are "worked out when it runs"


@dataclass(frozen=True)
class Finding:
    rule: str
    file: str
    where: str                  # for people: "Map001.json · event 3 (Innkeeper) · page 1"
    path: tuple                 # where the list (or the page) sits in its file
    message: str                # plain words: what was found and why it may matter


@dataclass(frozen=True)
class LintReport:
    findings: tuple = ()
    pages: int = 0              # command lists looked at
    not_checked: tuple = ()     # plain sentences: what the rules could not look at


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


def lint(files: dict, walk: Walk, only_file: str | None = None) -> LintReport:
    """Run every rule. `files` is {name: parsed JSON} and `walk` is the walk of the same files. With `only_file` the
    whole project is still analysed (an erase anywhere counts), but a picture is placed in that file."""
    lists = [cl for cl in walk.lists if cl.kind == COMMANDS]
    by_path = {(cl.file, cl.path): cl for cl in lists}
    common = _common_events(files, by_path)
    reach = _Reach(common)
    erases = _Erases(reach)
    findings: list = []
    findings.extend(_pictures_partly_erased(lists, erases))
    findings.extend(_pictures_never_erased(lists, erases, only_file))
    pages = _pages(files, by_path, reach)
    findings.extend(_autorun_never_ends(pages))
    findings.extend(_switch_left_on(pages))
    findings.sort(key=lambda f: (f.rule, f.file, tuple(str(step) for step in f.path)))
    return LintReport(tuple(findings), len(lists), _not_checked(lists))


# --------------------------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------------------------

def _common_events(files: dict, by_path: dict) -> dict:
    """{common event id: its command list}, for the lists the walker could read."""
    out: dict = {}
    data = files.get("CommonEvents.json")
    if isinstance(data, list):
        for position, entry in enumerate(data):
            if isinstance(entry, dict):
                cl = by_path.get(("CommonEvents.json", (position, "list")))
                if cl is not None:
                    out[position] = cl
    return out


class _Reach:
    """What a list can do: its own records and those of every common event it calls, however deep.

    Worked out with an explicit stack and a visited set, so a long chain of calls cannot overflow the stack, a
    common event that calls itself ends, and a common event reached by many paths is read once per list. The
    result for each list is kept, so that the rules ask for it again without walking again."""

    def __init__(self, common: dict):
        self.common = common
        self._memo: dict = {}

    def of(self, cl: CommandList) -> tuple:
        key = (cl.file, cl.path)
        if key not in self._memo:
            out: list = []
            seen = {key}
            todo = [cl]
            while todo:
                current = todo.pop()
                for record in current.records:
                    out.append(record)
                    if record.code == COMMON_EVENT and record.params and type(record.params[0]) is int:
                        called = self.common.get(record.params[0])
                        if called is not None and (called.file, called.path) not in seen:
                            seen.add((called.file, called.path))
                            todo.append(called)
            self._memo[key] = tuple(out)
        return self._memo[key]


class _Erases:
    """Which picture numbers a list erases, counting the common events it calls."""

    def __init__(self, reach: _Reach):
        self.reach = reach
        self._memo: dict = {}

    def of(self, cl: CommandList) -> frozenset:
        key = (cl.file, cl.path)
        if key not in self._memo:
            numbers: set = set()
            for record in self.reach.of(cl):
                if record.code == ERASE_PICTURE and record.params and type(record.params[0]) is int:
                    numbers.add(record.params[0])
                elif record.code in (SCRIPT, SCRIPT_MORE):
                    numbers |= _script_erases(record)
            self._memo[key] = frozenset(numbers)
        return self._memo[key]


def _script_erases(record: Record) -> set:
    """The picture numbers a script line erases by a number written in it (`$gameScreen.erasePicture(3)`)."""
    text = _script_text(record)
    return {int(m.group(1)) for m in _ERASE_CALL.finditer(text) if _WRITTEN_NUMBER.fullmatch(m.group(1))}


def _shown(cl: CommandList) -> dict:
    """{picture number: the first Show Picture record} for one list."""
    out: dict = {}
    for record in cl.records:
        if record.code == SHOW_PICTURE and record.params and type(record.params[0]) is int:
            out.setdefault(record.params[0], record)
    return out


def _numbers(items) -> str:
    return ", ".join(str(n) for n in sorted(items))


def _ends_with_erase(cl: CommandList) -> bool:
    """Is the last picture command of the list an Erase Picture (or a call that may clear)? A list that ends by
    showing pictures is a setup, and not having erased them is its job."""
    for record in reversed(cl.records):
        if record.code == ERASE_PICTURE or (record.code in (SCRIPT, SCRIPT_MORE) and _script_erases(record)):
            return True
        if record.code == SHOW_PICTURE:
            return False
        if record.code == COMMON_EVENT:
            return True                          # a call at the end may be the cleanup: do not judge
    return False


def _pictures_partly_erased(lists: list, erases: _Erases) -> list:
    out = []
    for cl in lists:
        shown = _shown(cl)
        if len(shown) < 2:
            continue
        erased = erases.of(cl)
        done = sorted(set(shown) & erased)
        left = sorted(set(shown) - erased)
        if done and left and len(left) <= len(done) and _ends_with_erase(cl):
            first = shown[left[0]]
            out.append(Finding(
                "pictures-partly-erased", cl.file, cl.label, cl.path,
                f"shows pictures {_numbers(shown)} and erases {_numbers(done)}, but nothing erases "
                f"{_numbers(left)} (picture {left[0]} is first shown at command {first.index + 1}). "
                "If this list is meant to clear the screen, it stops short."))
    return out


def _pictures_never_erased(lists: list, erases: _Erases, only_file: str | None = None) -> list:
    shown_at: dict = {}                         # picture number -> (list, record) of the first Show Picture
    erased_anywhere: set = set()
    for cl in lists:
        if only_file is None or cl.file == only_file:
            for number, record in _shown(cl).items():
                shown_at.setdefault(number, (cl, record))
        erased_anywhere |= erases.of(cl)
    out = []
    for number in sorted(set(shown_at) - erased_anywhere):
        cl, record = shown_at[number]
        out.append(Finding(
            "picture-never-erased", cl.file, cl.label, cl.path,
            f"picture {number} is shown (first at command {record.index + 1}) and no command in the project "
            "erases it, so it stays on the screen once it is shown."))
    return out


# --------------------------------------------------------------------------------------------
# Pages that run by themselves
# --------------------------------------------------------------------------------------------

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


def _writes_state(record: Record) -> bool:
    """A script line that writes a switch, a variable or a self switch, or erases an event."""
    return bool(_STATE_SCRIPT.search(_script_text(record)))


def _sure_ids(page: _Page) -> frozenset:
    """The commands of the page's own list that run on every run, in order: not inside a branch, a loop or a choice,
    and not after a command that may leave the list (Exit Event Processing, Jump to Label, Break Loop)."""
    if page.sure_ids is None:
        ids, stopped = set(), False
        for record in page.cl.records:
            if record.code in (EXIT_EVENT, JUMP_TO_LABEL, BREAK_LOOP):
                stopped = True
            if not stopped and not record.indent:
                ids.add(id(record))
        page.sure_ids = frozenset(ids)
    return page.sure_ids


def _final(page: _Page, effect) -> bool:
    """Do the writes of the page, read in order, leave the effect in place? `effect(record)` says True (the write
    brings it about), False (the write undoes it) or None (not about it). A write that always runs decides, and
    wipes out what came before; one that may not run (inside a branch, after a possible exit, in a called common
    event) can only add the chance that the effect happens."""
    sure = _sure_ids(page)
    certain, may = None, False
    for record in page.records:
        result = effect(record)
        if result is None:
            continue
        if id(record) in sure:
            certain, may = result, False
        elif result:
            may = True
    return bool(certain) or may


def _switch_write(record: Record, switch: int):
    """"on" or "off" when this Control Switches command writes the switch, otherwise None."""
    if record.code == CONTROL_SWITCHES and len(record.params) >= 3:
        start, end, value = record.params[0], record.params[1], record.params[2]
        if type(start) is int and type(end) is int and start <= switch <= end:
            return "off" if value == 1 else "on"
    return None


def _turns_off(page: _Page, switch: int) -> bool:
    """Does the page leave the switch off? Its writes are read in order, so an OFF that is followed by an ON does not
    count. The events that it starts run on their own schedule: an OFF there counts, whatever comes before."""
    def effect(record: Record):
        write = _switch_write(record, switch)
        return None if write is None else write == "off"
    return _final(page, effect) or any(_switch_write(record, switch) == "off" for record in page.started)


_START_EVENT = re.compile(r"\$gameMap\.event\(\s*0*([0-9]{1,9})\s*\)\.start\s*\(")   # starts another event of the map
_STATE_SCRIPT = re.compile(r"\.setValue\s*\(|\.erase\s*\(|\.eraseEvent\s*\(|\$gameMap\.erase"
                           r"|\$game(Switches|Variables|SelfSwitches)\._data", re.IGNORECASE)   # writes, not reads


def _makes_true(page: _Page, key: tuple) -> bool:
    """Can the page (or a common event it calls) make this condition of another page hold, and leave it so? The
    writes are read in order: an enabling write that is undone by a later one that always runs does not count."""
    kind = key[0]
    if any(_writes_state(record) for record in page.records):
        return True                              # a script may do anything

    def effect(record: Record):
        p = record.params
        if kind == "switch":
            write = _switch_write(record, key[1])
            return None if write is None else write == "on"
        if kind == "self" and record.code == CONTROL_SELF_SWITCH and len(p) >= 2 and p[0] == key[1]:
            return p[1] == 0
        if kind == "variable" and record.code == CONTROL_VARIABLES and len(p) >= 5 and type(p[0]) is int \
                and type(p[1]) is int and p[0] <= key[1] <= p[1]:
            return _can_reach(p, key[2] or 0)
        if kind == "actor" and record.code == CHANGE_PARTY_MEMBER and len(p) >= 2 and p[0] == key[1]:
            return p[1] == 0                     # added (1 is removed)
        if kind == "item" and record.code == CHANGE_ITEMS and len(p) >= 2 and p[0] == key[1]:
            return p[1] == 0                     # increased (1 is decreased)
        return None
    return _final(page, effect)


def _can_reach(params: list, threshold: int) -> bool:
    """Can this Control Variables command bring the variable to the threshold? Only a command that is known not
    to is refused: a constant that is too low, an addition of nothing or less, a subtraction of something."""
    operation, operand_type, operand = params[2], params[3], params[4]
    if operand_type != 0 or type(operand) is not int:
        return True                              # a value that is not known here
    if operation == 0:
        return operand >= threshold
    if operation == 1:
        return operand > 0
    if operation == 2:
        return operand < 0
    return True


def _implied(key: tuple, held: frozenset) -> bool:
    """Does a page that needs `held` already satisfy this condition? A variable condition is satisfied by the same
    variable with a threshold that is as high or higher."""
    if key in held:
        return True
    if key[0] == "variable":
        return any(k[0] == "variable" and k[1] == key[1] and (k[2] or 0) >= (key[2] or 0) for k in held)
    return False


def _hands_over(page: _Page) -> bool:
    """MZ runs the last page whose conditions hold. If the page can make all the conditions of a later page of its
    own event hold, that page takes over and this one stops: the usual "next step of a scene" pattern."""
    keys = page.keys
    for needs in page.later_needs:
        missing = [key for key in needs if not _implied(key, keys)]
        if missing and all(_makes_true(page, key) for key in missing):
            return True
    return False


def _shadowed(page: _Page) -> bool:
    """Is there a later page of the event that holds whenever this one does (it needs nothing more)? The engine runs
    the last page that holds, so this one never starts."""
    return any(all(_implied(key, page.keys) for key in needs) for needs in page.later_needs)


def _breaks_variable(page: _Page, record: Record):
    """True if this Control Variables command can take the page's own variable below its threshold, False if it is
    known to leave it at or above (`Set variable 3 = 1` for "at least 1"), None if it is not about that variable."""
    if record.code != CONTROL_VARIABLES or page.variable is None or len(record.params) < 5:
        return None
    start, end = record.params[0], record.params[1]
    if not (type(start) is int and type(end) is int and start <= page.variable <= end):
        return None
    threshold = next((k[2] or 0 for k in page.keys if k[0] == "variable"), 0)
    operation, operand_type, operand = record.params[2], record.params[3], record.params[4]
    if operand_type != 0 or type(operand) is not int:
        return True                              # a value that is not known here
    if operation == 0:
        return operand < threshold
    if operation == 1:
        return operand < 0
    if operation == 2:
        return operand > 0
    return True


def _can_end(page: _Page) -> bool:
    """Is there anything in the page (or in a common event it calls) that can make its own conditions false, or
    take it out of the way? A script that writes switches, variables or self switches may do it, so it counts."""
    own_event = not page.is_common              # in a common event there is no "this event": Erase Event and Self
    for record in page.started:                 # an event that the page starts: what it does ends the page too, except
        if record.code in (TRANSFER_PLAYER, GAME_OVER, RETURN_TO_TITLE):    # Erase Event and Self Switch, which act
            return True                          # on that event and not on this one
        if _writes_state(record) or _breaks_variable(page, record):
            return True
    for record in page.records:
        if record.code in (TRANSFER_PLAYER, GAME_OVER, RETURN_TO_TITLE):
            return True
        if own_event and record.code == ERASE_EVENT:
            return True
        if _writes_state(record):
            return True
    if own_event and page.self_letter is not None:      # it turns this page's own self switch off (another page that
        letter = page.self_letter                       # it selects is the hand-over rule), and leaves it so

        def own_letter(record: Record):
            if record.code == CONTROL_SELF_SWITCH and len(record.params) >= 2 and record.params[0] == letter:
                return record.params[1] == 1
            return None
        if _final(page, own_letter):
            return True
    if page.variable is not None and _final(page, lambda record: _breaks_variable(page, record)):
        return True                              # the variable ends below the threshold, and stays there
    return _hands_over(page) or any(_turns_off(page, s) for s in page.switches)


def _autorun_never_ends(pages: list) -> list:
    out = []
    for page in pages:
        if page.trigger != AUTORUN or page.has_item_or_actor or _shadowed(page) or _can_end(page):
            continue
        if not page.is_common and not any(record.code != 0 for record in page.cl.records):
            continue                             # an empty map page is never started by the engine; an autorun
                                                 # common event is, even when empty
        if not page.extra:
            why = "it has no condition, so it starts again as soon as it ends"
        else:
            why = f"it runs while {' and '.join(page.words)}, and nothing in it turns that off"
        plugins = sum(1 for record in page.records if record.code == PLUGIN_COMMAND)
        hint = (f" It has {plugins} plugin command{'s' if plugins != 1 else ''}, which the tool cannot read and "
                "which may end it.") if plugins else ""
        if page.started_ids:
            numbers = ", ".join(str(n) for n in page.started_ids)
            hint += (f" It starts event {numbers} of this map with a script; that event was looked at and does not "
                     "end it either.")
        out.append(Finding(
            "autorun-never-ends", page.cl.file, page.cl.label, page.cl.path,
            f"is an autorun page and {why}: once it starts, the game cannot get past it (autorun stops the "
            f"player and every other event until the page ends, and this one runs again and again).{hint}"))
    return out


def _after_write(state: str, turns_on: bool, sure: bool) -> str:
    """The state of a switch after one more write: a sure write decides; an uncertain one may or may not happen, so
    an ON becomes "computes" and an OFF turns a sure ON into "computes" too (it may be undone)."""
    if sure:
        return "sets" if turns_on else ""
    return "computes" if turns_on or state == "sets" else state


def _writes(page: _Page, key: tuple) -> str:
    """How the page leaves a condition of another page, going through its writes in order, so that a later write
    wins over an earlier one: "sets" (surely true at the end), "computes" (written from something not known here)
    or "" (not written, or surely not true at the end)."""
    kind = key[0]
    state = ""
    sure_ids = _sure_ids(page)
    for record in page.records:
        p = record.params
        sure = id(record) in sure_ids            # written on every run, in the page's own order: a write inside a
        # branch, a loop or a choice, after a possible exit, or one made by a called common event (whose place in the
        # order is not kept here), may or may not happen before the later page looks
        if kind == "switch" and record.code == CONTROL_SWITCHES and len(p) >= 3 and type(p[0]) is int \
                and type(p[1]) is int and p[0] <= key[1] <= p[1]:
            state = _after_write(state, p[2] == 0, sure)
        elif kind == "self" and record.code == CONTROL_SELF_SWITCH and len(p) >= 2 and p[0] == key[1]:
            state = _after_write(state, p[1] == 0, sure)
        elif kind == "variable" and record.code == CONTROL_VARIABLES and len(p) >= 5 and type(p[0]) is int \
                and type(p[1]) is int and p[0] <= key[1] <= p[1]:
            if sure and p[2] == 0 and p[3] == 0 and type(p[4]) is int:
                state = "sets" if p[4] >= (key[2] or 0) else ""     # Set, a constant, always run: known
            else:
                state = "computes"
    return state


def _stricter(key: tuple, page: _Page) -> bool:
    """Does this condition of the later page ask for more than the page already asks for? A variable condition is
    stricter only when its threshold is higher than the page's own for the same variable."""
    if key in page.keys:
        return False
    if key[0] == "variable":
        own = [k[2] or 0 for k in page.keys if k[0] == "variable" and k[1] == key[1]]
        if own:
            return (key[2] or 0) > max(own)
    return True


def _switch_left_on(pages: list) -> list:
    by_event: dict = {}
    for page in pages:
        if page.event_key[0].startswith("Map"):
            by_event.setdefault(page.event_key, []).append(page)
    out = []
    for group in by_event.values():
        group.sort(key=lambda p: p.order)
        group = [p for p in group if not _shadowed(p)]      # a page that a later one always overrides never runs
        for index, page in enumerate(group):
            if page.trigger not in (AUTORUN, PARALLEL):
                continue                         # only a page that runs by itself can keep a switch on
            found = _left_on(page, group[index + 1:])
            if found is not None:
                out.append(found)
    return out


def _left_on(page: _Page, later_pages: list):
    for switch in page.switches:
        if _turns_off(page, switch):
            continue
        for later in later_pages:
            if switch not in later.switches or not _turns_off(later, switch):
                continue
            stricter = [(k, w) for k, w in later.extra if _stricter(k, page)]
            if not stricter or any(k[0] in ("item", "actor") for k, _ in stricter):
                continue                         # no stricter condition, or one this rule cannot judge
            how = [_writes(page, k) for k, _ in stricter]
            if all(h == "sets" for h in how):
                continue                         # the page itself makes the later page's conditions true: a sequence
            needs = " and ".join(w for _, w in stricter)
            hint = ""
            if "computes" in how:
                hint = (" This page writes that variable from a value that is not known here; if it ends up too low, "
                        "nothing turns the switch off.")
            return Finding(
                "switch-left-on", page.cl.file, page.cl.label, page.cl.path,
                f"runs while switch {switch} is on and never turns it off. Page {later.order + 1} does turn it "
                f"off, but only when {needs}. While that is not so, this page keeps running and the switch "
                f"stays on.{hint}")
    return None


# --------------------------------------------------------------------------------------------
# What was not looked at
# --------------------------------------------------------------------------------------------

def _not_checked(lists: list) -> tuple:
    plugin = 0
    computed = 0
    for cl in lists:
        for record in cl.records:
            if record.code == PLUGIN_COMMAND:
                plugin += 1
            elif record.code in (SCRIPT, SCRIPT_MORE):
                text = _script_text(record)
                computed += sum(1 for m in _ERASE_CALL.finditer(text) if not _WRITTEN_NUMBER.fullmatch(m.group(1)))
    notes = []
    if plugin:
        notes.append(f"{plugin} plugin commands were not read: one of them might erase a picture or turn a switch "
                     "off, and the rules cannot see that.")
    if computed:
        notes.append(f"{computed} script lines erase a picture by a number that is worked out when the game runs, "
                     "so which picture they erase is not known.")
    notes.append("Only the events of the files given were looked at, and only the engine's own commands. An event "
                 "that a script starts with a plain number, $gameMap.event(65).start(), is followed; one started "
                 "any other way, or a switch that a plugin sets, is not.")
    return tuple(notes)


# --------------------------------------------------------------------------------------------
# The text of a report
# --------------------------------------------------------------------------------------------

def render(report: LintReport, limit: int = 15) -> list:
    """The report as lines for the console. Findings with the same message are shown once, with their places; each
    rule shows its first `limit` messages and counts the rest."""
    lists = "1 command list" if report.pages == 1 else f"{report.pages} command lists"
    lines = [f"Looked at {lists}. These are places to look at, not proven bugs; nothing was changed."]
    if not report.findings:
        lines.append("Nothing to look at: no rule found anything.")
    for rule, meaning in RULES.items():
        found = [f for f in report.findings if f.rule == rule]
        if not found:
            continue
        groups: dict = {}
        for finding in found:
            groups.setdefault(finding.message, []).append(finding)
        lines.append("")
        lines.append(f"{rule}: {meaning} ({len(found)})")
        for message, same in list(groups.items())[:limit]:
            if len(same) == 1:
                lines.append(f"  {same[0].where}")
                lines.append(f"    {message}")
            else:
                lines.append(f"  The same finding in {len(same)} places:")
                lines.append(f"    {message}")
                lines.extend(f"    - {f.where}" for f in same[:limit])
                if len(same) > limit:
                    lines.append(f"    - ... and {len(same) - limit} more")
        if len(groups) > limit:
            lines.append(f"  ... and {len(groups) - limit} more different findings")
    if report.not_checked:
        lines.append("")
        lines.append("Not looked at:")
        lines.extend(f"  {note}" for note in report.not_checked)
    return lines
