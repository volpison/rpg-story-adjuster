"""The explorer's model: a project as a tree of files, events and pages, and for one page the commands as nodes
with a source map. Pure: parsed files in, plain data out. Nothing here reads a file or can change a project.

Every command node knows two ranges inside its command list: the records it is made of (`records`, a half-open
range of list indexes) and the lines of the readable text it is written as (`lines`, a half-open range of
0-based line numbers of the list printed on its own, indented by nothing). They come from the same lifting and
the same printer the text uses, so they cannot disagree with it: no string matching. Anything the text cannot say
is marked `raw`: the tree shows what the tool understands and what it only keeps.

Two steps, so that a window stays quick on a big project:

  * `build_tree` is the skeleton: files, then events, common events or troops, then pages, with counts. A page
    has no children yet.
  * `list_nodes` builds the commands of one page (or common event) when it is opened.

`inspect` gives everything about one node: its original records, as the file holds them, and its text lines.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import blocks, printer
from .model import COMMANDS, CommandList, Walk
from .printer import list_owner

# kinds of node
FILE, OWNER, PAGE, COMMAND, BLOCK, SECTION, RAW_LIST = "file", "owner", "page", "command", "block", "section", "raw list"

TITLE_LIMIT = 100


@dataclass(frozen=True)
class Node:
    kind: str
    title: str                      # "Map001.json", "event 3 (Door)", "page 2", "set switch 5 = ON"
    summary: str = ""               # a short line: counts for a page, the first text line for a Show Text
    raw: bool = False               # kept exactly as the file has it, not understood (a `raw` line or a raw list)
    file: str = ""
    list_path: tuple = ()           # the command list the node belongs to (a page, a common event): its path in the file
    records: tuple | None = None    # (start, stop) of the records the node is made of, in the list
    lines: tuple | None = None      # (start, stop) of the node's text lines, in the list's text
    children: tuple = ()
    expandable: bool = False        # a page or common event: `list_nodes` gives its commands
    number: int = 0                 # the ID of an event, common event or troop; the page number, from 1


@dataclass(frozen=True)
class Inspection:
    """What the inspector shows for one node."""
    title: str
    properties: tuple               # ((name, value), ...) in the order to show them
    records: tuple                  # the node's records exactly as the file has them (deep copies)
    text: tuple                     # the node's lines of text


# --------------------------------------------------------------------------------------------
# the skeleton
# --------------------------------------------------------------------------------------------

def build_tree(files: dict, walk: Walk) -> tuple:
    """The files that have command lists, each with its events and their pages. `files` is {name: parsed JSON}."""
    by_file: dict = {}
    for cl in walk.lists:
        if cl.kind == COMMANDS and cl.file in files:
            by_file.setdefault(cl.file, []).append(cl)
    out = []
    for name in sorted(by_file):
        owners: dict = {}
        for cl in by_file[name]:
            owner_id, owner_name, page = list_owner(name, files[name], cl)
            owners.setdefault((owner_id, owner_name), []).append((page, cl))
        owner_nodes = []
        for (owner_id, owner_name), pages in owners.items():
            word = _owner_word(name)
            title = f"{word} {owner_id}" + (f" ({owner_name})" if owner_name else "")
            if pages[0][0] is None:                         # a common event holds its list itself
                cl = pages[0][1]
                owner_nodes.append(_list_node(OWNER, title, cl, name, owner_id))
            else:
                children = tuple(_list_node(PAGE, f"page {page}", cl, name, page) for page, cl in pages)
                total = sum(_size(cl) for _, cl in pages)
                owner_nodes.append(Node(OWNER, title, f"{_n(len(pages), 'page')}, {_n(total, 'record')}", file=name,
                                        children=children, number=owner_id))
        total_records = sum(_size(cl) for cl in by_file[name])
        out.append(Node(FILE, name, f"{_n(len(owner_nodes), _owner_word(name))}, {_n(total_records, 'record')}",
                        file=name, children=tuple(owner_nodes)))
    return tuple(out)


def _owner_word(name: str) -> str:
    return "common event" if name == "CommonEvents.json" else "troop" if name == "Troops.json" else "event"


def _n(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def _size(cl: CommandList) -> int:
    """How many entries the list has in the file: the walker skips entries that are not commands, the text keeps
    them (as a `raw list`), so the map counts them too."""
    return cl.size if cl.size >= 0 else len(cl.records)


def _list_node(kind: str, title: str, cl: CommandList, name: str, number: int) -> Node:
    return Node(kind, title, _n(_size(cl), "record"), file=name, list_path=cl.path,
                records=(0, _size(cl)), expandable=True, number=number)


def select(tree: tuple, file: str | None = None, event: int | None = None, page: int | None = None) -> tuple:
    """The part of the skeleton that the person asked for: one file, one event of it, one page of that. Raises
    ValueError with a sentence that says what is there instead."""
    nodes = tree
    if file is not None:
        nodes = tuple(n for n in tree if n.title == file)
        if not nodes:
            raise ValueError(f"{file} is not one of this project's event files. Files with events here: "
                             + (", ".join(n.title for n in tree) or "none") + ".")
    if event is not None:
        owners = tuple(o for n in nodes for o in n.children if o.number == event)
        if not owners:
            raise ValueError(f"There is no event {event} with commands" + (f" in {file}" if file else "") + ".")
        nodes = owners
    if page is not None:
        pages = tuple(p for o in nodes for p in o.children if p.number == page)
        if not pages:
            raise ValueError(f"There is no page {page} with commands" + (f" in event {event}" if event is not None else "") + ".")
        nodes = pages
    return nodes


# --------------------------------------------------------------------------------------------
# the commands of one list
# --------------------------------------------------------------------------------------------

def list_nodes(files: dict, cl: CommandList) -> tuple:
    """The nodes of one command list, with their source map. A list that is kept as a `raw list` is one node."""
    lines = printer.print_list(files[cl.file], cl)
    if lines and lines[0].strip() == "raw list":
        return (Node(RAW_LIST, "raw list", f"{_n(_size(cl), 'record')}, kept exactly as the file has them",
                     raw=True, file=cl.file, list_path=cl.path, records=(0, _size(cl)), lines=(0, len(lines))),)
    lifted = blocks.lift(cl.records)
    nodes, records, text = _make(lifted.nodes, cl, 0, 0)
    return nodes


def _make(nodes, cl: CommandList, record: int, line: int):
    """(nodes, record after them, line after them)."""
    out = []
    for node in nodes:
        out.append(None)
        made, record, line = _one(node, cl, record, line)
        out[-1] = made
    return tuple(out), record, line


def _one(node, cl: CommandList, record: int, line: int):
    text = printer.node_lines(node)
    size = blocks.record_count(node)
    if isinstance(node, blocks.Block):
        made = _block(node, text, cl, record, line)
        if made is not None:
            return made, record + size, line + len(text)
    return _leaf(node, text, cl, record, size, line), record + size, line + len(text)


def _leaf(node, text: list, cl: CommandList, record: int, size: int, line: int) -> Node:
    first = text[0].strip() if text else ""
    raw = first.startswith("raw ") or isinstance(node, blocks.Raw)
    summary = ""
    if len(text) > 1 and text[1].strip().startswith("|"):                # Show Text, Comment, Script: its first line
        summary = text[1].strip()
    return Node(COMMAND, _short(first), _short(summary), raw=raw, file=cl.file, list_path=cl.path,
                records=(record, record + size), lines=(line, line + len(text)))


def _block(node, text: list, cl: CommandList, record: int, line: int):
    """The node of a block with its head body and its sections as children, or None if the pieces do not add up
    to the lines and records the block really has (then it is shown as one command, never with a wrong map)."""
    rec, ln = record + 1, line + 1
    children = []
    head, rec, ln = _make(node.head, cl, rec, ln)
    children.extend(head)
    if blocks.opens_with_body(node):
        rec += 1                                          # the empty record that ends the head body
    for section in node.sections:
        start_rec, start_line = rec, ln
        body, rec, ln = _make(section.body, cl, rec + 1, ln + 1)
        # a body ends with its own empty record (code 0), which the text does not show
        rec += 1
        heading = text[start_line - line].strip()
        children.append(Node(SECTION, _short(heading), "", raw=heading.startswith("raw "), file=cl.file,
                             list_path=cl.path, records=(start_rec, rec), lines=(start_line, ln), children=body))
    rec += 1
    ln += 1
    if ln != line + len(text) or rec != record + blocks.record_count(node):
        return None
    first = text[0].strip()
    return Node(BLOCK, _short(first), "", raw=first.startswith("raw "), file=cl.file, list_path=cl.path,
                records=(record, rec), lines=(line, ln), children=tuple(children))


def _short(text: str) -> str:
    return text if len(text) <= TITLE_LIMIT else text[:TITLE_LIMIT - 1] + "…"


# --------------------------------------------------------------------------------------------
# the inspector
# --------------------------------------------------------------------------------------------

def inspect(files: dict, walk: Walk, node: Node) -> Inspection:
    """The properties of a node, its original records and its text lines. For a file or an event the records are
    empty: they belong to its pages."""
    cl = _list_of(walk, node)
    if cl is None or node.records is None:
        props = [("kind", node.kind), ("title", node.title), ("summary", node.summary)]
        return Inspection(node.title, tuple(props), (), ())
    lines = printer.print_list(files[cl.file], cl)
    start, stop = node.records
    if node.kind == RAW_LIST:                                # every entry the file has, also those that are no command
        records = tuple(_copy(entry) for entry in _entries(files, cl)[start:stop])
    else:
        records = tuple(_copy(r.source) for r in cl.records[start:stop])
    text_range = node.lines if node.lines is not None else (0, len(lines))
    text = tuple(lines[text_range[0]:text_range[1]])
    props = [("kind", node.kind), ("title", node.title), ("file", node.file), ("place in the file", _path(cl.path)),
             ("records", f"{start + 1} to {stop}" if stop > start else "none"),
             ("text lines", f"{text_range[0] + 1} to {text_range[1]}"),
             ("understood", "no, kept exactly as the file has it" if node.raw else "yes")]
    return Inspection(node.title, tuple(props), records, text)


def list_of(walk: Walk, node: Node):
    """The command list a node belongs to (for a page or common event, the list itself), or None."""
    return _list_of(walk, node)


def entries(files: dict, cl: CommandList) -> list:
    """Every entry the file has in the list, also those that are no command."""
    return _entries(files, cl)


def _entries(files: dict, cl: CommandList) -> list:
    value = files[cl.file]
    for step in cl.path:
        value = value[step]
    return value


def _list_of(walk: Walk, node: Node):
    for cl in walk.lists:
        if cl.kind == COMMANDS and cl.file == node.file and cl.path == node.list_path and node.list_path:
            return cl
    return None


def _copy(value):
    import copy
    return copy.deepcopy(value)


def _path(path: tuple) -> str:
    return "/".join(str(step) for step in path)


# --------------------------------------------------------------------------------------------
# the text tree (the `explore` command)
# --------------------------------------------------------------------------------------------

def render_tree(files: dict, walk: Walk, nodes: tuple, expand: bool = False, depth: int = 0) -> list:
    """Lines of text for the skeleton `nodes`; with `expand`, the commands of every page, with their record and
    text line ranges (counted from 1)."""
    out = []
    for node in nodes:
        out.append("  " * depth + node.title + (f"  ({node.summary})" if node.summary else ""))
        out.extend(render_tree(files, walk, node.children, expand, depth + 1))
        if expand and node.expandable:
            cl = _list_of(walk, node)
            if cl is not None:
                out.extend(_render_commands(list_nodes(files, cl), depth + 1))
    return out


def _render_commands(nodes: tuple, depth: int) -> list:
    out = []
    for node in nodes:
        records = f"{node.records[0] + 1}-{node.records[1]}" if node.records[1] - node.records[0] > 1 else f"{node.records[0] + 1}"
        lines = f"{node.lines[0] + 1}-{node.lines[1]}" if node.lines[1] - node.lines[0] > 1 else f"{node.lines[0] + 1}"
        mark = "  [raw]" if node.raw else ""
        out.append(f"{'  ' * depth}records {records} · text {lines} · {node.title}{mark}"
                   + (f"  {node.summary}" if node.summary else ""))
        out.extend(_render_commands(node.children, depth + 1))
    return out
