"""The corpus: a small hand-made project that holds every shape the block rules describe, and some the rules
must refuse. Nothing here is cut from a real game: the text is invented, and every indent is written out by
hand (never produced by `lower`), so the gates test the code against an independent description.

`write_corpus(folder)` writes it as a data folder, in the compact layout MZ writes. `RAW_LISTS` names the lists
that are meant to be kept raw (what is wrong with each is in the comment above it), so a change that makes a
good list raw, or a bad list good, fails a test.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path


def c(code, indent, params=None, **extra):
    """One command as MZ writes it: code, indent, parameters, then any extra keys."""
    d = {"code": code, "indent": indent, "parameters": [] if params is None else params}
    d.update(extra)
    return d


END = c(0, 0)                                    # the empty line that ends a list


def text(indent, *lines):
    return [c(101, indent, ["", 0, 0, 2, "Narrator"])] + [c(401, indent, [line]) for line in lines]


ROUTE = {"list": [{"code": 1, "indent": None}, {"code": 15, "parameters": [4], "indent": None},
                  {"code": 0}], "repeat": False, "skippable": False, "wait": True}

# --- good lists -------------------------------------------------------------------------------

EVERYTHING = (
    text(0, "Hello, traveller.", "The road is long.")
    + [c(108, 0, ["a note"]), c(408, 0, ["and its second line"]),
       c(355, 0, ["var x = 1;"]), c(655, 0, ["x += 1;"]),
       c(357, 0, ["PluginName", "Command", "Label", {"arg": "1"}]), c(657, 0, ["arg = 1"]),
       c(205, 0, [-1, ROUTE]), c(505, 0, [ROUTE["list"][1]]),
       c(302, 0, [0, 1, 0, 0, False]), c(605, 0, [0, 2, 0, 0]),
       c(105, 0, [2, False]), c(405, 0, ["scrolling line"]),
       # a branch with an else, and a branch nested in a loop in a branch
       c(111, 0, [0, 1, 0]), c(121, 1, [1, 1, 0]), c(0, 1),
       c(411, 0), c(122, 1, [1, 1, 0, 0, 5]), c(0, 1),
       c(412, 0),
       c(111, 0, [1, 1, 0, 1, 0]),
       c(112, 1),
       c(111, 2, [0, 2, 0]), c(113, 3), c(0, 3), c(412, 2),
       c(0, 2),
       c(413, 1),
       c(0, 1),
       c(412, 0),
       # three choices with a "When Cancel" branch, then two without
       c(102, 0, [["one", "two", "three"], -2, 0, 2, 0]),
       c(402, 0, [0, "one"])] + text(1, "You chose one.") + [c(0, 1),
       c(402, 0, [1, "two"]), c(0, 1),
       c(402, 0, [2, "three"]), c(0, 1),
       c(403, 0), c(0, 1),
       c(404, 0),
       c(102, 0, [["yes", "no"], 1, 0, 2, 0]),
       c(402, 0, [0, "yes"]), c(0, 1),
       c(402, 0, [1, "no"]), c(0, 1),
       c(404, 0),
       # battles: none, win only (a plain command), escape, lose, both
       c(301, 0, [0, 1, False, False]),
       c(301, 0, [0, 1, True, False]), c(601, 0), c(0, 1), c(602, 0), c(0, 1), c(604, 0),
       c(301, 0, [0, 1, False, True]), c(601, 0), c(0, 1), c(603, 0), c(0, 1), c(604, 0),
       c(301, 0, [0, 1, True, True]), c(601, 0), c(0, 1), c(602, 0), c(0, 1), c(603, 0), c(0, 1), c(604, 0),
       # a command the table does not know, at the top and inside a block
       c(9001, 0, ["from a plugin", {"nested": [1, 2.5, None, True]}]),
       c(111, 0, [0, 3, 0]), c(9002, 1, []), c(0, 1), c(412, 0),
       END])

# an editor plugin folds blocks and writes "collapsed": true on the opener, the else and the choice
FOLDED = [
    c(111, 0, [0, 5, 0], collapsed=True), c(121, 1, [1, 1, 0]), c(0, 1),
    c(411, 0, collapsed=True), c(0, 1),
    c(412, 0),
    c(102, 0, [["a", "b"], -1, 0, 2, 0], collapsed=True),
    c(402, 0, [0, "a"], collapsed=True), c(0, 1),
    c(402, 0, [1, "b"]), c(0, 1),
    c(404, 0),
    c(112, 0, collapsed=True), c(0, 1), c(413, 0),
    c(121, 0, [2, 2, 0], note="kept"),
    END]

EMPTY = [END]
ONLY_UNKNOWN = [c(9100, 0, [1]), c(9101, 0, ["x"]), END]

# --- lists that must be kept raw (and still come back exactly) ---------------------------------

# a branch without its end
NO_END = [c(111, 0, [0, 1, 0]), c(121, 1, [1, 1, 0]), c(0, 1), END]
# the closing line of the list is missing
NO_CLOSING_LINE = [c(121, 0, [1, 1, 0])]
# a body that does not end with its empty line
NO_EMPTY_LINE = [c(111, 0, [0, 1, 0]), c(121, 1, [1, 1, 0]), c(412, 0), END]
# an indent the structure does not give
WRONG_INDENT = [c(121, 0, [1, 1, 0]), c(121, 2, [1, 1, 0]), END]
# a continuation line with no command before it
STRAY_CONTINUATION = [c(401, 0, ["orphan"]), END]
# a battle that says it has branches but has none
BATTLE_WITHOUT_BRANCHES = [c(301, 0, [0, 1, True, True]), c(604, 0), END]
# keys in another order than code, indent, parameters
ODD_KEY_ORDER = [{"code": 121, "parameters": [1, 1, 0], "indent": 0}, END]
# an extra key on a line the tree keeps no keys for (a continuation line)
KEY_ON_CONTINUATION = [c(108, 0, ["a"]), c(408, 0, ["b"], collapsed=True), END]

RAW_LISTS = {
    "no end": NO_END, "no closing line": NO_CLOSING_LINE, "no empty line": NO_EMPTY_LINE,
    "wrong indent": WRONG_INDENT, "stray continuation": STRAY_CONTINUATION,
    "battle without branches": BATTLE_WITHOUT_BRANCHES, "odd key order": ODD_KEY_ORDER,
    "key on a continuation line": KEY_ON_CONTINUATION,
}
GOOD_LISTS = {"everything": EVERYTHING, "folded": FOLDED, "empty": EMPTY, "only unknown": ONLY_UNKNOWN}


def page(commands, **conditions):
    return {"conditions": conditions, "moveRoute": {"list": [{"code": 0, "parameters": []}], "repeat": True,
                                                    "skippable": False, "wait": False},
            "list": copy.deepcopy(commands)}


def project_data() -> dict:
    """{file name: parsed JSON}: one map with an event per list, a common event file and a troop file."""
    events = [None]
    for i, commands in enumerate([*GOOD_LISTS.values(), *RAW_LISTS.values()], start=1):
        events.append({"id": i, "name": f"EV{i:03}", "x": i, "y": 1, "pages": [page(commands, switch1Valid=True,
                                                                                    switch1Id=1)]})
    game_map = {"displayName": "Corpus", "width": 20, "height": 2, "data": [0] * 40, "events": events}
    common = [None,
              {"id": 1, "name": "Greeting", "switchId": 1, "trigger": 0, "list": text(0, "Hi.") + [copy.deepcopy(END)]},
              {"id": 2, "name": "Loop forever", "switchId": 2, "trigger": 2,
               "list": [c(112, 0), c(230, 1, [30]), c(0, 1), c(413, 0), END]}]
    troops = [None, {"id": 1, "name": "Slimes", "members": [],
                     "pages": [{"conditions": {}, "span": 0, "list": [c(121, 0, [5, 5, 1]), END]},
                               {"conditions": {"switchValid": True, "switchId": 3}, "span": 1, "list": [END]}]}]
    return {"Map001.json": game_map, "CommonEvents.json": common, "Troops.json": troops}


def write_corpus(folder, data: dict | None = None) -> Path:
    """Write the corpus as a data folder in MZ's compact UTF-8 layout and return the folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "System.json").write_bytes(b'{"gameTitle":"Corpus"}')
    for name, value in (data or project_data()).items():
        (folder / name).write_bytes(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return folder
