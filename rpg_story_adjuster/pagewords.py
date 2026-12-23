"""One line of plain words about when a page or common event starts: its trigger and its conditions.

Pure: a page (or common event) dictionary in, a sentence out. It is for reading on the console (`print`); the
line is written as a `#` comment, which the text parser ignores, so reading such text back changes nothing.
A value of an unexpected shape never crashes it and is never turned into "no condition"."""
from __future__ import annotations

_PAGE_TRIGGERS = {0: "action button", 1: "player touch", 2: "event touch", 3: "autorun", 4: "parallel"}
_COMMON_TRIGGERS = {1: "autorun", 2: "parallel"}
_FLAGS = ("switch1Valid", "switch2Valid", "variableValid", "selfSwitchValid", "itemValid", "actorValid")


def _number(value) -> bool:
    return type(value) is int


def _ticked(c: dict, flag: str) -> bool | None:
    """True when the condition is ticked, False when it is not (false or missing), None when the flag holds
    something else: the engine may treat that as ticked, so it is neither "ticked" nor "not ticked" here."""
    value = c.get(flag)
    if value is True:
        return True
    return False if value is False or value is None else None


def _conditions(c: dict) -> tuple:
    """`(words, unreadable)`: the conditions that are ticked and readable, and whether a ticked one could not be
    read (so the page must not be called unconditional)."""
    words, unreadable = [], any(_ticked(c, flag) is None for flag in _FLAGS)
    for flag, key in (("switch1Valid", "switch1Id"), ("switch2Valid", "switch2Id")):
        if _ticked(c, flag):
            if _number(c.get(key)):
                words.append(f"switch {c[key]} is on")
            else:
                unreadable = True
    if _ticked(c, "variableValid"):
        if _number(c.get("variableId")) and _number(c.get("variableValue")):
            words.append(f"variable {c['variableId']} is at least {c['variableValue']}")
        else:
            unreadable = True
    letter = c.get("selfSwitchCh")
    if _ticked(c, "selfSwitchValid"):
        # One printable character: the sentence must stay on one line of the text, whatever the file holds.
        if isinstance(letter, str) and len(letter) == 1 and letter.isprintable():
            words.append(f"self switch {letter} is on")
        else:
            unreadable = True
    if _ticked(c, "itemValid"):
        if _number(c.get("itemId")):
            words.append(f"the party has item {c['itemId']}")
        else:
            unreadable = True
    if _ticked(c, "actorValid"):
        if _number(c.get("actorId")):
            words.append(f"actor {c['actorId']} is in the party")
        else:
            unreadable = True
    return words, unreadable


def describe_page(page) -> str | None:
    """`starts: autorun; needs: switch 5 is on and variable 2 is at least 3` for a map event page, or None
    when the page has no readable trigger. A condition that is ticked but cannot be read is said to be there
    (`a condition this tool cannot show`), never left out: a page is called unconditional only when it is."""
    if not isinstance(page, dict) or not _number(page.get("trigger")) or page["trigger"] not in _PAGE_TRIGGERS:
        return None
    conditions = page.get("conditions")
    words, unreadable = _conditions(conditions) if isinstance(conditions, dict) else ([], True)
    if unreadable:
        words.append("a condition this tool cannot show")
    needs = "needs: " + " and ".join(words) if words else "no condition"
    return f"starts: {_PAGE_TRIGGERS[page['trigger']]}; {needs}"


def describe_common(event) -> str | None:
    """`starts: autorun while switch 5 is on`, `starts: parallel while switch 5 is on`, or `starts: when called
    by an event, item or skill` for a common event. None for a trigger this tool does not know."""
    if not isinstance(event, dict) or not _number(event.get("trigger")):
        return None
    if event["trigger"] == 0:
        return "starts: when called by an event, item or skill"
    if event["trigger"] not in _COMMON_TRIGGERS:
        return None                                         # a value this tool does not know: say nothing
    word = _COMMON_TRIGGERS[event["trigger"]]
    if _number(event.get("switchId")) and event["switchId"] > 0:
        return f"starts: {word} while switch {event['switchId']} is on"
    return f"starts: {word}, but no switch is chosen"
