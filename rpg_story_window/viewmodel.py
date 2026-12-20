"""What the window shows, as plain data. Pure: no Qt, no disk except `load`, which only reads.

The window asks this module for everything and shows what it gets: the tree's nodes (`children`), and for a
selected node the properties, the records of its whole command list with the node's records marked, and the
text of that list with the node's lines marked (`list_view`). It calls the same functions as the `explore`
command, so the window and the command line cannot disagree."""
from __future__ import annotations

import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from rpg_story_adjuster import explore, report, textsearch
from rpg_story_adjuster.apply import (UNDOABLE, ROLLBACK_FAILED, ApplyError, NothingToApply, apply_plan,
                                      apply_text_plan, list_operations, undo_blocker, undo_operation)
from rpg_story_adjuster.checktext import TextCheckError
from rpg_story_adjuster.model import COMMANDS
from rpg_story_adjuster.printer import list_owner, print_file, print_list
from rpg_story_adjuster.printout import text_name
from rpg_story_adjuster.plan import make_plan
from rpg_story_adjuster.model import Walk
from rpg_story_adjuster.project import (ProjectError, data_folder, join_parts, read_parts, read_snapshot,
                                        system_names, map_names)
from rpg_story_adjuster.project import report as say
from rpg_story_adjuster.textjson import dumps
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan
from rpg_story_adjuster.speed import without_gc
from rpg_story_adjuster.textplan import make_text_plan

KINDS = (SWITCH, VARIABLE)

MAP_ONLY = "map without events"            # a row for a map that MapInfos.json lists and the tree has no events for


@dataclass(frozen=True)
class Loaded:
    folder: Path
    files: dict
    walk: object
    tree: tuple
    problems: tuple = ()                     # sentences about what could not be read
    unread: tuple = ()                       # of those, the files left out whole (the walker never saw them)
    names: dict = field(default_factory=dict)    # {"switch": {number: name}, "variable": {...}} from System.json
    parts: dict = field(default_factory=dict, compare=False, repr=False)    # what each file gave: reused by a reload
    maps: dict = field(default_factory=dict)     # {"Map028.json": MapName} from MapInfos.json (display only)

    @property
    def empty(self) -> bool:
        return not any(node.kind == explore.FILE for node in self.tree)      # rows of maps without events do not count


@dataclass(frozen=True)
class ListView:
    """The command list of a node, as the inspector shows it: its records and its text, each with the part that
    belongs to the node. Ranges are half-open and count from 0 (the first line is line 0)."""
    title: str
    records: tuple                            # one line of compact JSON per entry of the list
    text: tuple                               # the lines of the list's text
    record_range: tuple
    text_range: tuple


@without_gc
def load(path, previous: Loaded | None = None, progress: Callable | None = None) -> Loaded:
    """Read a project folder (or its data folder). Raises `ProjectError` with a sentence if there is none.
    With `previous` (an earlier `Loaded` of the same folder) only the files whose bytes changed are read again."""
    folder = data_folder(Path(path))
    same = previous is not None and previous.folder == folder
    parts = read_parts(folder, previous.parts if same else None, keep=True, progress=progress)
    say(progress, "Building the tree")
    unprintable = [name for name, part in parts.items() if part.data is not None and part.non_finite]   # 1e400 ...
    usable = {name: part for name, part in parts.items() if name not in unprintable}
    joined, read_problems, _ = join_parts(usable)
    walk = Walk(joined.lists, joined.problems[len(read_problems):], joined.slots)     # as `walk_files` gives it
    files = {name: part.data for name, part in usable.items() if part.data is not None}
    unread = tuple([f"{p.file} {p.message}." for p in read_problems]
                   + [f"{name} holds a number too large to show (such as 1e400), so it was not read. "
                      f"Fix or remove that number in the file and open the project again." for name in unprintable])
    sentences = unread + tuple(f"{p}." for p in walk.problems)
    maps = map_names(folder)
    tree = with_map_rows(explore.build_tree(files, walk), maps, files, parts)
    return Loaded(folder, files, walk, tree, sentences, unread, system_names(folder), parts, maps)


def inside_counts(maps: dict) -> Counter:
    """How many maps sit directly under each map id. A map listed as its own parent does not count for itself."""
    return Counter(info.parent for name, info in maps.items() if info.parent != int(name[3:-5]))


def with_map_rows(tree: tuple, maps: dict, files: dict, parts: dict) -> tuple:
    """The tree plus a row for every map that MapInfos.json lists and that has no events (so no row of its own): often
    a map that is only a folder for other maps in the editor. The rows come in file-name order among the others.
    A map whose file could not be read gets none (the problem is already told); one whose file is not in the data
    folder gets a row that says so. Display only: these rows have no text to edit and no commands."""
    have = {node.file for node in tree if node.kind == explore.FILE}
    inside_of = inside_counts(maps)                                     # counted once: how many maps sit under each map
    extra = []
    for name in maps:
        if name in have or (name in parts and name not in files):
            continue
        inside = inside_of[int(name[3:-5])]
        if name not in parts:
            summary = "not in the data folder"
        elif (state := events_of(files[name])) == EVENTS_UNKNOWN:       # no list of events to go by
            summary = "no list of events in the file"
        elif state == SOME_EVENTS:                                      # events whose commands could not be read
            summary = "events, but no commands to show"
        elif inside:
            summary = "no events, a folder for " + (f"{inside} maps" if inside != 1 else "1 map")
        else:
            summary = "no events"
        extra.append(explore.Node(MAP_ONLY, name, summary, file=name))
    return tuple(sorted(tree + tuple(extra), key=lambda node: node.title))


def children(loaded: Loaded, node: explore.Node) -> tuple:
    """The child nodes to show under `node`: the skeleton's own, or, for a page that has none yet, its commands."""
    if node.children or not node.expandable:
        return node.children
    cl = explore.list_of(loaded.walk, node)
    return explore.list_nodes(loaded.files, cl) if cl is not None else ()


def details(loaded: Loaded, node: explore.Node) -> explore.Inspection:
    info = explore.inspect(loaded.files, loaded.walk, node)
    if node.kind in (explore.FILE, MAP_ONLY) and node.file in loaded.maps:
        info = replace(info, properties=tuple(info.properties) + map_properties(loaded.maps, node.file)
                       + ((("note", map_only_note(loaded, node)),) if node.kind == MAP_ONLY else ()))
    return info


NO_EVENTS, SOME_EVENTS, EVENTS_UNKNOWN = "none", "some", "unknown"


def events_of(data) -> str:
    """What a map file says about its events: `NO_EVENTS` only when it has an `events` list with nothing in it,
    `SOME_EVENTS` when that list holds an event or is not shaped like a map's list, and `EVENTS_UNKNOWN` when the
    file has no `events` list at all (missing or null) or is not a map's shape: nothing may be called "no events"
    or "has events" when that is not known."""
    if not isinstance(data, dict):
        return EVENTS_UNKNOWN
    events = data.get("events")
    if events is None:
        return EVENTS_UNKNOWN
    if isinstance(events, list) and not any(e is not None for e in events):
        return NO_EVENTS
    return SOME_EVENTS


def map_only_note(loaded: Loaded, node: explore.Node) -> str:
    """What to tell about a row of a map that has no events."""
    if node.file not in loaded.parts:
        return "MapInfos.json lists this map, but its file is not in the data folder."
    state = events_of(loaded.files.get(node.file))
    if state == EVENTS_UNKNOWN:
        return "This map file has no list of events, so the program cannot tell whether the map has any."
    if state == SOME_EVENTS:
        if any(node.file in sentence for sentence in loaded.problems):
            return ("This map has events, but the tree shows no commands for them. "
                    "The problems listed for the project say why.")
        return "This map has events, but none of them has an event page with commands to show."
    inside = inside_counts(loaded.maps)[int(node.file[3:-5])] > 0
    return ("This map has no events. It only serves as a folder for other maps (they are the maps inside it)."
            if inside else "This map has no events.")


def map_properties(maps: dict, file: str) -> tuple:
    """The lines about a map for the Properties box, from MapInfos.json: its name, where it sits, the map it is
    inside (as a file name, to find it in the tree) and the maps inside it."""
    info = maps[file]

    def named(other: str) -> str:
        found = maps.get(other)
        return f"{other} ({found.name or 'no name'})" if found is not None else f"{other} (not listed in MapInfos.json)"

    lines = [("map name", info.name or "(none)"), ("map path", " › ".join(info.path))]
    lines.append(("parent map", named(f"Map{info.parent:03d}.json") if info.parent else "none (a top-level map)"))
    own = int(file[3:-5])
    inside = sorted((other for other, found in maps.items() if found.parent == own and other != file),
                    key=lambda other: (maps[other].order, other))
    if inside:
        lines.append(("maps inside it", f"{len(inside)}: " + short_files([named(other) for other in inside], shown=4)))
    return tuple(lines)


def list_view(loaded: Loaded, node: explore.Node):
    """The `ListView` for a node that belongs to a command list, or None (a file, an event with several pages)."""
    cl = explore.list_of(loaded.walk, node)
    if cl is None or node.records is None:
        return None
    entries = explore.entries(loaded.files, cl)
    text = print_list(loaded.files[cl.file], cl)
    text_range = node.lines if node.lines is not None else (0, len(text))
    return ListView(node.title, tuple(dumps(e, compact=True) for e in entries), tuple(text), node.records, text_range)


def place_key(node: explore.Node) -> tuple:
    """What names a row of the tree in a way that survives reading the project again: its kind, file, number (the ID
    of an event, the page number) and where its records start. Not its title: a command's words change when it is
    edited, and an event's name can change in the editor."""
    return (node.kind, node.file, node.number, node.records[0] if node.records else None)


def map_label(maps: dict | None, file: str) -> str:
    """Where a map file sits in the editor's map tree, in words: "Campus › Campus_Night". An unnamed map under other
    maps ends its path with its file stem ("Campus › Map030"), so that a search for a map above it finds it. Empty
    when MapInfos.json does not know the file, or when the map has no name and no parent (the label would only repeat
    the file name)."""
    info = (maps or {}).get(file)
    return " › ".join(info.path) if info is not None and (info.name or len(info.path) > 1) else ""


def title_of(node: explore.Node, maps: dict | None = None) -> str:
    """The text of a tree row: the title, marked when the tool only keeps the node exactly as it is. The row of a
    map file also says the map's name and where it sits (from MapInfos.json), which the tree search finds too."""
    title = node.title + ("  [raw]" if node.raw else "")
    where = map_label(maps, node.file) if node.kind in (explore.FILE, MAP_ONLY) else ""
    return f"{title}  —  {where}" if where else title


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


# --------------------------------------------------------------------------------------------
# giving a switch or variable a new number: preview, apply, undo (all writing is done by `apply`)
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Preview:
    """What a change would do, for people, and the plan that `apply` would run."""
    folder: Path
    plan: object                             # plan.Plan
    lines: tuple                             # the preview text, as `plan` prints it
    can_apply: bool                          # the plan has no conflicts and something to change
    needs_confirmation: bool                 # it leaves uses on the old number, or the search had holes
    parts: dict = field(default_factory=dict, compare=False, repr=False)   # what was read: `apply` reuses it


@dataclass(frozen=True)
class Outcome:
    ok: bool
    lines: tuple                             # plain sentences to show


def parse_number(text: str):
    """A whole number typed in a box: digits only (no sign, no spaces inside), more than 0. None otherwise."""
    text = text.strip()
    if not text or any(ch not in "0123456789" for ch in text):
        return None
    try:
        number = int(text)
    except ValueError:                       # more digits than Python converts
        return None
    return number if number > 0 else None


def describe_progress(text: str, done: int | None = None, total: int | None = None) -> str:
    """One line for the progress dialog: what is happening, and "(3 of 20)" when the files are counted."""
    if done is not None and total:
        return f"{text} ({done} of {total})"
    return text + "…"


def apply_enabled(preview: Preview, confirmed: bool) -> bool:
    """Whether the Apply button may be pressed: the plan can be applied and, when it asks for it, was confirmed."""
    return preview.can_apply and (confirmed or not preview.needs_confirmation)


def preview_change(path, kind: str, old: int, new: int, previous: Loaded | None = None,
                   progress: Callable | None = None) -> Preview:
    """Read the project afresh and plan giving `kind` `old` the number `new`. Changes nothing. May raise
    ProjectError (the folder is not a project)."""
    try:
        reuse = previous.parts if previous is not None and previous.folder == data_folder(Path(path)) else None
        snapshot = read_snapshot(Path(path), reuse, progress=progress)       # files unchanged since `previous` are not parsed again
    except OSError as e:                     # e.g. the folder can no longer be listed
        raise ProjectError(f"The project could not be read ({e.strerror or e}). Check that you may read the game "
                           "folder and that no other program is holding it open, then try again.") from None
    say(progress, "Making the plan")
    plan = make_plan(snapshot.walk, [(kind, old, new)], snapshot.limits, snapshot.signatures)
    return Preview(Path(path), plan, tuple(report.render_plan(plan)),
                   plan.ok and bool(plan.changes or plan.splits), plan.needs_confirmation, snapshot.parts)


_BACKUP_TROUBLE = ("The backups of this project could not be used: {error}. Check that you may write in the game "
                   "folder and that no other program is holding it open, then try again.")


def apply_change(preview: Preview, confirm: bool, progress: Callable | None = None) -> Outcome:
    """Apply a preview with `apply`'s own checks, backup and verification. Never raises: a refusal is an Outcome
    whose sentences say what happened and what to do."""
    try:
        result = apply_plan(preview.folder, preview.plan, confirm=confirm, previous=preview.parts, progress=progress)
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = result["files"]
    lines = [f"Done: {result['numbers']} {'number' if result['numbers'] == 1 else 'numbers'} changed in "
             f"{len(files)} {'file' if len(files) == 1 else 'files'} ({short_files(files)})."]
    if result.get("splits"):
        lines.append(f"{result['splits']} {'range' if result['splits'] == 1 else 'ranges'} of IDs split into "
                     "several commands.")
    lines.append("Checked after writing: the files the plan did not name are unchanged, the uses the plan moved no "
                 "longer name the old number, and the new number holds exactly the uses that moved to it.")
    if any(item.category != "computed" for item in preview.plan.left):
        lines.append("As you confirmed, some uses stay on the old number (see the preview): look at them yourself.")
    if preview.plan.incomplete:
        lines.append("The search had gaps (a file that could not be read, or commands the tool does not know), so "
                     "other uses of the old number may remain: see the notes in the preview.")
    lines.append("Backup of the originals: " + str(result["folder"]))
    lines.append("To put everything back: Edit > Undo and backups.")
    return Outcome(True, tuple(lines))


# --------------------------------------------------------------------------------------------
# editing the text of one page: preview, apply (the text machinery of `apply-text`; Undo is the same Undo)
# --------------------------------------------------------------------------------------------

class PageText:
    """The text of one page, event or file to edit: what `print` writes for it, with its base line. `text` is made
    when it is first asked for (a whole file takes a moment to print, and a row is selected far more often than its
    text is edited)."""

    def __init__(self, title: str, file: str, text, scope: str = "page"):
        self.title = title                   # "Map014.json · event 3 (Innkeeper) · page 1"
        self.file = file                     # "Map014.json"
        self.scope = scope                   # what the text holds: "page", "event" (all its pages) or "file" (all of it)
        self._text = text                    # the text, or a function that makes it

    @property
    def text(self) -> str:
        if callable(self._text):
            self._text = self._text()
        return self._text

    def __eq__(self, other) -> bool:
        return isinstance(other, PageText) and (self.title, self.file, self.scope, self.text) == (
            other.title, other.file, other.scope, other.text)

    __hash__ = None


def page_text(loaded: Loaded, node: explore.Node) -> PageText | None:
    """The editable text of the page a node belongs to, or None (a file, an event with several pages, a file
    the tool could not read). It is made from what the window has read, like the text pane."""
    cl = explore.list_of(loaded.walk, node)
    if cl is None or cl.kind != COMMANDS or cl.file not in loaded.files:
        return None
    event, _name, page = list_owner(cl.file, loaded.files[cl.file], cl)
    return PageText(cl.label, cl.file, print_file(cl.file, loaded.files[cl.file], event, page))


def text_to_edit(loaded: Loaded, node: explore.Node) -> PageText | None:
    """The text to edit for the row that is selected: a page, all the pages of an event, or a whole file (every
    event of it). The same text `print` writes, with its base line, so it is checked, previewed and applied like a
    page's. None for a row that has no text to edit (a command inside a page is part of its page's text)."""
    if node.kind == explore.FILE and node.file in loaded.files:
        return PageText(f"{node.file} \u00b7 all of the file", node.file, lambda: print_file(node.file, loaded.files[node.file]), "file")
    if node.kind == explore.OWNER and node.children and node.file in loaded.files:
        event = node.number
        return PageText(f"{node.file} \u00b7 {node.title} \u00b7 {len(node.children)} page{'s' if len(node.children) != 1 else ''}", node.file,
                        lambda: print_file(node.file, loaded.files[node.file], event), "event")
    return page_text(loaded, node)


def files_with_text(loaded: Loaded) -> list:
    """What the person can pick from to edit several files at once: [(file name, a few words about it)], in the
    order of the tree."""
    return [(node.file, (f"{where} — " if (where := map_label(loaded.maps, node.file)) else "") + node.summary)
            for node in loaded.tree if node.kind == explore.FILE]


def texts_of_files(loaded: Loaded, names) -> list:
    """The text to edit of each named file (all of it), in the order asked; a name the project does not have is
    left out."""
    wanted = list(dict.fromkeys(names))
    nodes = {node.file: node for node in loaded.tree if node.kind == explore.FILE}
    return [text_to_edit(loaded, nodes[name]) for name in wanted if name in nodes]


def printed_texts(loaded: Loaded, progress: Callable | None = None) -> dict:
    """The printed text of every file that has event commands, as {file name: text}, in the order of the tree: what a
    search and replace across the project looks through."""
    names = [name for name, _ in files_with_text(loaded)]
    say(progress, "Printing the text of the project")
    return {text.file: text.text for text in texts_of_files(loaded, names)}


@dataclass(frozen=True)
class SearchRequest:
    """What the person asked a search and replace to do. `skip` holds the `Match.key` of the places left unticked."""
    needle: str
    replacement: str = ""
    match_case: bool = False
    whole_word: bool = False
    everywhere: bool = False
    skip: frozenset = frozenset()

    @property
    def criteria(self) -> tuple:
        """What decides which places match (not what they are replaced by)."""
        return (self.needle, self.match_case, self.whole_word, self.everywhere)


def search_texts(texts: dict, request: SearchRequest) -> textsearch.Search:
    """Where the word is. Raises ValueError (with a sentence for the person) when it cannot search."""
    return textsearch.find(texts, request.needle, request.match_case, request.whole_word, request.everywhere)


def replaced_texts(texts: dict, request: SearchRequest) -> dict:
    """The files that the request changes, as {file name: new text}. Raises ProjectError when there is nothing to
    change or the replacement cannot be used."""
    try:
        replaced = textsearch.replace(texts, request.needle, request.replacement, request.match_case,
                                      request.whole_word, request.everywhere, request.skip)
    except ValueError as e:
        raise ProjectError(str(e)) from None
    changed = {file: text for file, text in replaced.items() if text != texts[file]}      # "a" -> "a" changes nothing
    if not changed:
        raise ProjectError("Nothing would change: either no place is ticked or the replacement is the same as the text.")
    return changed


def replace_summary(texts: dict, request: SearchRequest, plan) -> tuple:
    """Lines for the top of a find-and-replace preview: what was asked, the places ticked, and what the checked plan
    says would really change (command lists and files), so the person can compare it with the diff below it, which
    hides the lines around a change. The second count comes from the plan, not from the words: the parser ignores
    some changes (a space before a command, a replacement equal to the text), and only the plan knows."""
    options = [name for name, on in (("match case", request.match_case), ("whole word", request.whole_word),
                                     ("also names and choices", request.everywhere)) if on]
    asked = f'Find and replace: "{request.needle}" -> "{request.replacement}"' + (f" ({', '.join(options)})" if options else "")
    ticked: dict = {}
    for match in textsearch.find(texts, request.needle, request.match_case, request.whole_word,
                                 request.everywhere).matches:
        if match.key not in request.skip:
            ticked[match.file] = ticked.get(match.file, 0) + 1
    changing: dict = {}
    for change in plan.changes:
        changing[change.file] = changing.get(change.file, 0) + 1

    def count(n: int, word: str) -> str:
        return f"{n} {word}" if n == 1 else f"{n} {word}s"

    def listed(counts: dict) -> str:
        return short_files(f"{file} ({number})" for file, number in counts.items())
    lists = sum(changing.values())
    return (asked,
            f"Ticked: {count(sum(ticked.values()), 'place')} in {count(len(ticked), 'file')}: {listed(ticked)}.",
            f"Would really change: {count(lists, 'command list')} in {count(len(changing), 'file')}: {listed(changing)}.",
            "A place can leave its list as it was (the replacement is the same as the text, or only spacing that the "
            "program ignores changes). The diff below shows each change with a few lines around it.",
            "")


@dataclass(frozen=True)
class TextPreview:
    """What applying the edited text would do. It has the same fields as `Preview` where the dialog asks."""
    folder: Path
    plan: object                             # textplan.TextPlan
    lines: tuple
    can_apply: bool
    needs_confirmation: bool = False         # a warning never blocks (see the preview), so nothing to tick


def refuse_temp_inside(path: Path) -> None:
    """A preview writes nothing inside a game project, not even its temporary file: refuse when the system's
    temporary folder is inside it."""
    try:
        project = data_folder(path).resolve()
        scratch = Path(tempfile.gettempdir()).resolve()
    except (OSError, ProjectError):
        raise ProjectError("The game folder cannot be found any more, so it cannot be checked that the temporary "
                           "folder is outside it. Open the project again (File, Open project…). Your text is still "
                           "in the editor.") from None
    root = project.parent if project.name.lower() == "data" else project      # the game folder; a data-only folder is its own
    if root == scratch or root in scratch.parents:
        raise ProjectError("The computer's temporary folder is inside the game folder, and a preview does not write "
                           "there. Set the TEMP (or TMPDIR) folder to a place outside the game, or work on a copy "
                           "of the game, then try again. Your text is still in the editor.")


def preview_text_change(path, file: str, edited: str, progress: Callable | None = None) -> TextPreview:
    """Plan carrying the edited text of one file's page into the project. Changes nothing. The text is checked
    exactly as `plan-text` checks a file (it is written to a temporary file outside the project for that). May
    raise ProjectError (the folder is not a project)."""
    return preview_texts_change(path, {file: edited}, progress)


def preview_texts_change(path, texts: dict, progress: Callable | None = None) -> TextPreview:
    """The same for the text of several files at once ({file name: edited text}): one plan, so one Apply, one
    backup and one Undo. Changes nothing. May raise ProjectError."""
    say(progress, "Checking your text against the project")
    refuse_temp_inside(Path(path))
    try:
        with tempfile.TemporaryDirectory() as folder:
            targets = {}
            for file, edited in texts.items():
                targets[file] = Path(folder) / text_name(file)
                targets[file].write_text(edited, encoding="utf-8", newline="")

            def say_yours(line: str) -> str:
                for file, target in targets.items():
                    line = line.replace(str(target), "your text" if len(targets) == 1 else f"your text of {file}")
                return line
            try:
                plan = make_text_plan(Path(path), list(targets.values()))
            except TextCheckError as e:
                raise ProjectError(say_yours(str(e))) from None
            lines = tuple(say_yours(line) for line in report.render_text_plan(plan))
    except OSError as e:
        raise ProjectError(f"Your text could not be checked ({e.strerror or e}). Check that you may read the game "
                           "folder, that the temporary folder has room, and that no other program is holding the "
                           "files open, then try again. Your text is still in the editor.") from None
    return TextPreview(Path(path), plan, lines, plan.ok and bool(plan.changes))


def apply_text_change(preview: TextPreview, progress: Callable | None = None) -> Outcome:
    """Apply a text preview with `apply-text`'s own checks, backup and verification. Never raises."""
    try:
        result = apply_text_plan(preview.folder, preview.plan, progress=progress)
    except NothingToApply as e:
        return Outcome(False, (str(e),))
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = result["files"]
    lists = result["lists"]
    return Outcome(True, (
        f"Done: {lists} command {'list' if lists == 1 else 'lists'} changed in {len(files)} "
        f"{'file' if len(files) == 1 else 'files'} ({short_files(files)}).",
        "Checked after writing: no other file changed, every changed list says what your text said, and the "
        "changed files print and read back.",
        "Backup of the originals: " + str(result["folder"]),
        "To put everything back: Edit > Undo and backups."))


@dataclass(frozen=True)
class Undoable:
    """What Undo would put back: `label` in a few words, empty when there is nothing; `problem` when the backups
    could not be read (then the label is empty too, and the problem says why)."""
    label: str = ""
    problem: str = ""
    operation: str = ""                      # its name in the backups: what Undo must be told to restore


SHOWN_FILES = 3                              # file names written out in a sentence before "and N more"


def short_files(files, shown: int = SHOWN_FILES) -> str:
    """File names for a sentence: all of them when there are few, else the first ones and how many more
    ("A.json, B.json, C.json and 99 more")."""
    names = [str(f) for f in files]
    if len(names) <= shown + 1:                  # "and 1 more" would say no more than the name itself
        return ", ".join(names)
    return f"{', '.join(names[:shown])} and {len(names) - shown} more"


def _what(operation: dict, fallback: str) -> str:
    """A change in a few words: "switch 24 -> 900", "your text edit in Map001.json"."""
    label = fallback
    if operation.get("kind") == "text":
        per_file = operation.get("lists_per_file")
        if isinstance(per_file, dict) and per_file:
            label = "your text edit in " + short_files(sorted(str(name) for name in per_file))
    pairs = operation.get("pairs")
    if operation.get("kind") == "renumber" and isinstance(pairs, list):
        label = ", ".join(f"{p[0]} {p[1]} -> {p[2]}" for p in pairs if isinstance(p, list) and len(p) == 3) or label
    return label


_STATE_WORDS = {"applied": "Applied", "undone": "Put back", "rolled-back": "Failed, files put back at once",
                "applying": "Interrupted", "rollback-failed": "Failed, some files not put back"}


@dataclass(frozen=True)
class BackupRow:
    """One change in the backups, for the list: what the person reads, and what Undo needs to be told."""
    operation: str                           # its name in the backups
    when: str                                # "2026-12-16 14:03"
    what: str
    state: str                               # a few words
    files: tuple                             # the files it changed
    detail: str                              # sentences for the selected row
    can_put_back: bool                       # the button is enabled (Undo still checks again)
    undoable: bool = False                   # Undo would consider it: not already put back, not a failed one


@dataclass(frozen=True)
class BackupList:
    rows: tuple = ()                         # newest first
    problem: str = ""                        # the backups could not be read (then there are no rows)


def backup_rows(path) -> BackupList:
    """Every change in the project's backups, newest first, each with a plain-words state and whether it can be put
    back now. Reads only; never raises."""
    try:
        operations = list_operations(Path(path))
        seen: dict = {}                                     # each file is read once for the whole list
        rows = [_row(Path(path), o, seen) for o in reversed(operations)]
    except ProjectError as e:
        return BackupList(problem=str(e))
    except ApplyError as e:
        return BackupList(problem=" ".join(str(e).splitlines()))
    except OSError as e:
        return BackupList(problem=_BACKUP_TROUBLE.format(error=e))
    return BackupList(tuple(rows))


def _row(path: Path, o: dict, seen: dict) -> BackupRow:
    created = str(o.get("created", ""))
    when = created.replace("T", " ")[:16] or str(o.get("operation", ""))
    files = tuple(sorted(o.get("files", {})))
    blocker = undo_blocker(path, o, seen)
    sentences = [f"Changed {len(files)} {'file' if len(files) == 1 else 'files'}: {short_files(files)}."]
    if o.get("reason") and o.get("status") in ("rolled-back", "rollback-failed"):
        sentences.append("What went wrong: " + " ".join(str(o["reason"]).splitlines()[:2]))
    sentences.append(blocker or ("Putting it back restores the files of this change from the backup that was "
                                 "made when it was applied (no new backup is made). Close RPG Maker MZ first."))
    return BackupRow(str(o.get("operation", "")), when, _what(o, "a change"),
                     _STATE_WORDS.get(o.get("status"), str(o.get("status"))), files, " ".join(sentences),
                     blocker is None, o.get("status") in UNDOABLE)


def last_change(path) -> Undoable:
    """The operation `undo_last` would pick: the newest that Undo can still handle (applied, interrupted, or one
    whose rollback failed)."""
    try:
        operations = [o for o in list_operations(Path(path)) if o.get("status") in UNDOABLE]
    except ProjectError as e:
        return Undoable(problem=str(e))
    except ApplyError as e:
        return Undoable(problem=" ".join(str(e).splitlines()))
    except OSError as e:
        return Undoable(problem=_BACKUP_TROUBLE.format(error=e))
    if not operations:
        return Undoable()
    last = operations[-1]
    label = _what(last, "the last change")
    if last.get("status") == ROLLBACK_FAILED:
        label += " (it could not be fully put back: Undo finishes the job)"
    return Undoable(label, operation=str(last.get("operation", "")))


def undo_last(path, operation: str = "", progress: Callable | None = None) -> Outcome:
    """Put back the files of a change from its backup (`undo`'s own checks): the one named (what the person was
    asked about), or the latest. Never raises."""
    try:
        done = undo_operation(Path(path), operation or None, progress=progress)
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = done["restored"]
    return Outcome(True, (f"Undone: {len(files)} {'file' if len(files) == 1 else 'files'} put back"
                          f"{' (' + ', '.join(files) + ')' if files else ''}.",))
