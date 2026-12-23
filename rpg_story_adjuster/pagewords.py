"""One line of plain words about when a page or common event starts: its trigger and its conditions.

Pure: a page (or common event) dictionary in, a sentence out. It is for reading on the console (`print`); the
line is written as a `#` comment, which the text parser ignores, so reading such text back changes nothing.
A value of an unexpected shape is left out of the sentence, never a crash."""
from __future__ import annotations

_PAGE_TRIGGERS = {0: "action button", 1: "player touch", 2: "event touch", 3: "autorun", 4: "parallel"}
_COMMON_TRIGGERS = {1: "autorun", 2: "parallel"}


def _number(value) -> bool:
    return type(value) is int


def _conditions(c: dict) -> list:
    words = []
    for flag, key in (("switch1Valid", "switch1Id"), ("switch2Valid", "switch2Id")):
        if c.get(flag) is True and _number(c.get(key)):
            words.append(f"switch {c[key]} is on")
    if c.get("variableValid") is True and _number(c.get("variableId")) and _number(c.get("variableValue")):
        words.append(f"variable {c['variableId']} is at least {c['variableValue']}")
    letter = c.get("selfSwitchCh")
    # One printable character: the sentence must stay on one line of the text, whatever the file holds.
    if c.get("selfSwitchValid") is True and isinstance(letter, str) and len(letter) == 1 and letter.isprintable():
        words.append(f"self switch {letter} is on")
    if c.get("itemValid") is True and _number(c.get("itemId")):
        words.append(f"the party has item {c['itemId']}")
    if c.get("actorValid") is True and _number(c.get("actorId")):
        words.append(f"actor {c['actorId']} is in the party")
    return words


def describe_page(page) -> str | None:
    """`starts: autorun; needs: switch 5 is on and variable 2 is at least 3` for a map event page, or None
    when the page has no readable trigger."""
    if not isinstance(page, dict) or not _number(page.get("trigger")) or page["trigger"] not in _PAGE_TRIGGERS:
        return None
    conditions = page.get("conditions")
    words = _conditions(conditions) if isinstance(conditions, dict) else []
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
    return f"starts: {word}; no condition"
