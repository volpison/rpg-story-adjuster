"""What a page does to the conditions of pages: ends itself, hands over, leaves a switch on or off."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import (
    BREAK_LOOP, CHANGE_ITEMS, CHANGE_PARTY_MEMBER, CONTROL_SELF_SWITCH, CONTROL_SWITCHES, CONTROL_VARIABLES,
    ERASE_EVENT, EXIT_EVENT, GAME_OVER, JUMP_TO_LABEL, RETURN_TO_TITLE, TRANSFER_PLAYER)
from rpg_story_adjuster.lint.pages import _Page, _implied
from rpg_story_adjuster.lint.scripts import _writes_state
from rpg_story_adjuster.model import Record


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


def _hands_over(page: _Page) -> bool:
    """MZ runs the last page whose conditions hold. If the page can make all the conditions of a later page of its
    own event hold, that page takes over and this one stops: the usual "next step of a scene" pattern."""
    keys = page.keys
    for needs in page.later_needs:
        missing = [key for key in needs if not _implied(key, keys)]
        if missing and all(_makes_true(page, key) for key in missing):
            return True
    return False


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
