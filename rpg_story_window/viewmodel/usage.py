"""Where a switch or variable is used, and the way from a use to its row in the tree."""
from __future__ import annotations

from __future__ import annotations

from dataclasses import dataclass

from rpg_story_adjuster import explore, report
from rpg_story_adjuster.scan import scan

from .tree import Loaded, children


# --------------------------------------------------------------------------------------------
# where a switch or variable is used
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Use:
    """One row of the answer: what to show, the group it belongs to, and where it is (file and path, to jump to)."""
    text: str
    group: str                               # "slot", "range", "condition", "script", "text" or "maybe"
    file: str
    path: tuple


@dataclass(frozen=True)
class Found:
    heading: str                             # "Switch 10 is used in 3 places, in 2 files."
    uses: tuple                              # of `Use`, sorted by file and place
    notes: tuple                             # what was not searched or could not be read, in plain words


def choices(loaded: Loaded, kind: str) -> tuple:
    """The named switches or variables of the game, as the picker lists them: "10  Met the innkeeper"."""
    return tuple(f"{number}  {name}" for number, name in sorted(loaded.names.get(kind, {}).items()))


def parse_pick(text: str):
    """The number a picker text stands for: the digits it starts with ("10  Met the innkeeper", "10"). None when
    there are none or the number is 0."""
    digits = ""
    for ch in text.strip():
        if ch not in "0123456789":
            break
        digits += ch
    try:
        number = int(digits)
    except ValueError:                                       # no digits, or more than Python converts (thousands)
        return None
    return number if number > 0 else None


def find_uses(loaded: Loaded, kind: str, number: int) -> Found:
    """Every place the switch or variable is used, one row each, in the words of the `scan` command."""
    result = scan(loaded.walk, kind, number)
    name = f"{kind.capitalize()} {number}"
    given = loaded.names.get(kind, {}).get(number)
    if given:
        name += f" ({given})"
    uses = []
    for h in sorted(result.hits, key=lambda h: (h.file, h.path)):
        uses.append(Use(f"{h.file} · {report.describe_hit(h)}", "slot", h.file, h.path))
    for r in sorted(result.ranges, key=lambda r: (r.file, r.path)):
        text = report.describe_range(r)                      # its label already starts with the file
        uses.append(Use((text if text.startswith(f"{r.file} · ") else f"{r.file} · {text}") + " (inside a range)",
                        "range", r.file, r.path))
    for c in sorted(result.conditions, key=lambda c: (c.file, c.path)):
        uses.append(Use(f"{c.file} · {report.describe_condition(c)}", "condition", c.file, c.path))
    for t in sorted(result.scripts + result.texts, key=lambda t: (t.file, t.path)):
        uses.append(Use(f"{t.file} · {report.describe_text(t)}", t.where, t.file, t.path))
    for t in sorted(result.dynamic, key=lambda t: (t.file, t.path)):
        uses.append(Use(f"{t.file} · {report.describe_dynamic(t)} (may or may not be {name})", "maybe", t.file, t.path))
    if uses:
        places = "place" if len(uses) == 1 else "places"
        files = len({u.file for u in uses})
        heading = f"{name} is named in {len(uses)} {places}, in {files} {'file' if files == 1 else 'files'}."
    else:
        heading = f"{name} was not found in any place that was searched."
    lines = report.render(result)
    start = next((i for i, line in enumerate(lines) if line.startswith("Looked at ")), len(lines))
    notes = tuple(f"Could not read: {sentence}" for sentence in loaded.unread) \
        + tuple(line for line in lines[start:] if line)
    return Found(heading, tuple(uses), notes)


def locate(loaded: Loaded, file: str, path: tuple):
    """Where a use sits in the tree, as the child positions to follow from the top (file, event, page, then the
    commands and blocks down to the command). The page itself when the use is not in a command (a condition).
    None when the tree does not show it (a file or page without commands)."""
    for fi, file_node in enumerate(loaded.tree):
        if file_node.title != file:
            continue
        for oi, owner in enumerate(file_node.children):
            candidates = [((fi, oi), owner)] if owner.expandable else \
                [((fi, oi, pi), page) for pi, page in enumerate(owner.children)]
            for route, node in candidates:
                lp = node.list_path
                if not lp:
                    continue
                if path[:len(lp)] == lp and len(path) > len(lp) and isinstance(path[len(lp)], int):
                    return route + _descend(loaded, node, path[len(lp)])
                if path[:len(lp) - 1] == lp[:-1] and len(path) >= len(lp):
                    return route
    return None


def locate_place(loaded: Loaded, file: str, owner: int, page: int, owner_slot: int = 0, page_slot: int = 0):
    """Where an event, common event or troop (`owner` is its number) and its page sit in the tree, as the child
    positions to follow from the top: the page, or the common event itself (page 0). None when the tree does not show
    it (the project changed since the text was printed, or the place has no commands). The slots are those of the
    match (`textsearch.Match`): the position of the row among the file's rows and of the page among its pages. They
    are checked against the numbers, so a tree that no longer fits the text gives None, not another place."""
    for fi, file_node in enumerate(loaded.tree):
        if file_node.title != file:
            continue
        if owner_slot >= len(file_node.children) or file_node.children[owner_slot].number != owner:
            return None
        node = file_node.children[owner_slot]
        if node.expandable:
            return (fi, owner_slot)
        if page_slot < len(node.children) and node.children[page_slot].number == page:
            return (fi, owner_slot, page_slot)
        return (fi, owner_slot)                      # the event is there, the page is not: the nearest place
    return None


def _descend(loaded: Loaded, node: explore.Node, record: int) -> tuple:
    """The positions of the commands, from the page down, that hold the record (as deep as the tree goes)."""
    route = []
    kids = children(loaded, node)
    while kids:
        for i, kid in enumerate(kids):
            if kid.records is not None and kid.records[0] <= record < kid.records[1]:
                route.append(i)
                kids = kid.children
                break
        else:
            break
    return tuple(route)
