"""What the window shows, as plain data. Pure: no Qt, no disk except `load`, which only reads.

The window asks this module for everything and shows what it gets: the tree's nodes (`children`), and for a
selected node the properties, the records of its whole command list with the node's records marked, and the
text of that list with the node's lines marked (`list_view`). It calls the same functions as the `explore`
command, so the window and the command line cannot disagree."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster import explore
from rpg_story_adjuster.printer import print_list
from rpg_story_adjuster.project import data_folder, load_files
from rpg_story_adjuster.textjson import dumps
from rpg_story_adjuster.walker import walk_files


@dataclass(frozen=True)
class Loaded:
    folder: Path
    files: dict
    walk: object
    tree: tuple
    problems: tuple = ()                     # sentences about what could not be read

    @property
    def empty(self) -> bool:
        return not self.tree


@dataclass(frozen=True)
class ListView:
    """The command list of a node, as the inspector shows it: its records and its text, each with the part that
    belongs to the node. Ranges are half-open and count from 0 (the first line is line 0)."""
    title: str
    records: tuple                            # one line of compact JSON per entry of the list
    text: tuple                               # the lines of the list's text
    record_range: tuple
    text_range: tuple


def _has_non_finite(value) -> bool:
    """True when the value holds a number JSON cannot write back (1e400 is read as infinity)."""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, float):
            if v != v or v in (float("inf"), float("-inf")):
                return True
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return False


def load(path) -> Loaded:
    """Read a project folder (or its data folder). Raises `ProjectError` with a sentence if there is none."""
    folder = data_folder(Path(path))
    files, problems = load_files(folder)
    unprintable = [name for name, data in files.items() if _has_non_finite(data)]
    for name in unprintable:
        del files[name]
    walk = walk_files(files)
    sentences = tuple([f"{p.file} {p.message}." for p in problems]
                      + [f"{name} holds a number too large to show (such as 1e400), so it was not read. "
                         f"Fix or remove that number in the file and open the project again." for name in unprintable]
                      + [f"{p}." for p in walk.problems])
    return Loaded(folder, files, walk, explore.build_tree(files, walk), sentences)


def children(loaded: Loaded, node: explore.Node) -> tuple:
    """The child nodes to show under `node`: the skeleton's own, or, for a page that has none yet, its commands."""
    if node.children or not node.expandable:
        return node.children
    cl = explore.list_of(loaded.walk, node)
    return explore.list_nodes(loaded.files, cl) if cl is not None else ()


def details(loaded: Loaded, node: explore.Node) -> explore.Inspection:
    return explore.inspect(loaded.files, loaded.walk, node)


def list_view(loaded: Loaded, node: explore.Node):
    """The `ListView` for a node that belongs to a command list, or None (a file, an event with several pages)."""
    cl = explore.list_of(loaded.walk, node)
    if cl is None or node.records is None:
        return None
    entries = explore.entries(loaded.files, cl)
    text = print_list(loaded.files[cl.file], cl)
    text_range = node.lines if node.lines is not None else (0, len(text))
    return ListView(node.title, tuple(dumps(e, compact=True) for e in entries), tuple(text), node.records, text_range)


def title_of(node: explore.Node) -> str:
    """The text of a tree row: the title, marked when the tool only keeps the node exactly as it is."""
    return node.title + ("  [raw]" if node.raw else "")
