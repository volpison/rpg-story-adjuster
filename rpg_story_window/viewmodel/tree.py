"""What the window shows, as plain data. Pure: no Qt, no disk except `load`, which only reads.

The window asks this module for everything and shows what it gets: the tree's nodes (`children`), and for a
selected node the properties, the records of its whole command list with the node's records marked, and the
text of that list with the node's lines marked (`list_view`). It calls the same functions as the `explore`
command, so the window and the command line cannot disagree."""
from __future__ import annotations

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from rpg_story_adjuster import explore
from rpg_story_adjuster.printer import print_list
from rpg_story_adjuster.model import Walk
from rpg_story_adjuster.project import (data_folder, join_parts, read_parts, system_names, map_names)
from rpg_story_adjuster.project import report as say
from rpg_story_adjuster.textjson import dumps
from rpg_story_adjuster.scan import SWITCH, VARIABLE
from rpg_story_adjuster.speed import without_gc

from .outcome import short_files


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
