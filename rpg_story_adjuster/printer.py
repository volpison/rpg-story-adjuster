"""Blocks to text: the readable form of an event list (docs/technical/syntax.md, version 1).

Pure: values in, text out. Nothing here reads or writes a file, and nothing can change a project.

Every command has a friendly form in `forms.py` and `routes.py` when the text can say exactly what the
parameters say, and is a `raw` line (its code and its parameters as JSON) when it cannot: the text is
complete and exact for any project. Besides the friendly forms, the final forms are:

  * the header, the headings (file, event, page, common event, troop) and their closing lines;
  * the block keywords: `else`, `when N`, `when cancel`, `if win` / `if escape` / `if lose` and the closers
    `end if`, `end loop`, `end choices`, `end battle`, each only when it says exactly what the records say;
  * text lines between pipes under Show Text, Scrolling Text, Comment, Script and Plugin Command;
  * extra keys (an editor plugin's `"collapsed": true`) as a JSON object after `@` at the end of the line;
  * `raw list`, for a command list that does not follow the block rules or cannot be written line by line.

The rule behind all of it: a form is used only if the text says exactly what the records say. Anything the
text cannot say exactly is written as a `raw` line (or, for a whole list, as `raw list`), never dropped.
The text is a function of the list alone: the same blocks always give the same text, byte for byte.
"""
from __future__ import annotations

import unicodedata
from typing import Iterable

from . import blocks, forms, routes, shops
from .commands import table
from .model import COMMANDS
from .pagewords import describe_common, describe_page
from .patch import same_json
from .fingerprint import lists_fingerprint
from .textformat import BASE_WORD, FORMAT, HEADER, INDENT, VERSION  # noqa: F401  (the printer's own names for them)
from .textjson import dumps as _json
from .walker import walk_files


# The words of the sections and closers (syntax.md). A section with parameters the word cannot say is a raw line.
_SECTION_WORDS = {411: "else", 403: "when cancel", 601: "if win", 602: "if escape", 603: "if lose"}
_CLOSER_WORDS = {412: "end if", 413: "end loop", 404: "end choices", 604: "end battle"}
# Continuation lines that are text lines when their parameters are one string: Show Text, Scrolling Text,
# Comment, Script and Plugin Command lines.
_TEXT_CONTINUATIONS = frozenset({401, 405, 408, 655, 657})

# --------------------------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------------------------

def print_file(name: str, value, event: int | None = None, page: int | None = None,
               describe: bool = False) -> str:
    """The text of one data file: its header, then every event page, common event or troop page that has a
    command list. `name` is the file's name ("Map014.json"); `value` is its parsed JSON.

    `event` (an event, common event or troop ID) and `page` (counted from 1) keep only that part, for reading:
    the result is then not the whole file and is not meant to be read back.

    `describe` adds a `#` comment line under each page and common event heading with its trigger and conditions
    (`pagewords.py`), for reading on the console. The parser ignores it; the default is off, so the text that
    is saved, compared and edited never has it."""
    base = lists_fingerprint(name, value)
    out = [HEADER, *([f"{BASE_WORD} {base}"] if base else []), f"file {_json(name)}"]
    lists = [cl for cl in walk_files({name: value}).lists if cl.kind == COMMANDS]
    if event is not None or page is not None:
        lists = [cl for cl in lists if _wanted(name, value, cl, event, page)]
    if name == "CommonEvents.json":
        _common_events(value, lists, out, describe)
    elif name == "Troops.json":
        _grouped(value, lists, out, "troop", pages_at=1, depth=0, describe=describe)
    else:
        _grouped(value, lists, out, "event", pages_at=("events",), depth=0, describe=describe)
    out.append("end file")
    return "\n".join(out) + "\n"


def _wanted(name: str, value, cl, event, page) -> bool:
    """Is this list the page asked for? A common event has no pages: only `event` selects it."""
    if name == "CommonEvents.json":
        return (event is None or _id(value[cl.path[0]], cl.path[0]) == event) and page in (None, 1)
    offset = 0 if name == "Troops.json" else 1
    owner = value[cl.path[offset]] if name == "Troops.json" else value["events"][cl.path[offset]]
    return ((event is None or _id(owner, cl.path[offset]) == event)
            and (page is None or cl.path[offset + 2] + 1 == page))


def _common_events(value, lists, out: list, describe: bool = False) -> None:
    for cl in lists:
        index = cl.path[0]
        event = value[index]
        out.append(f"common event {_id(event, index)} {_json(_name(event))}")
        words = describe_common(event) if describe else None
        if words:
            out.append(f"{INDENT}# {words}")
        out.extend(_list_lines(value, cl, 1))
        out.append("end common event")


def _grouped(value, lists, out: list, word: str, pages_at, depth: int, describe: bool = False) -> None:
    """Events of a map (path: events, i, pages, j, list) or troops (path: i, pages, j, list)."""
    current = None
    for cl in lists:
        path = cl.path
        offset = 1 if word == "event" else 0
        index, page = path[offset], path[offset + 2]
        owner = value["events"][index] if word == "event" else value[index]
        if current != index:
            if current is not None:
                out.append(f"end {word}")
            out.append(f"{word} {_id(owner, index)} {_json(_name(owner))}")
            current = index
        out.append(f"{INDENT}page {page + 1}")
        if describe and word == "event":
            words = describe_page(_page_of(owner, page))
            if words:
                out.append(f"{INDENT}{INDENT}# {words}")
        out.extend(_list_lines(value, cl, 2))
        out.append(f"{INDENT}end page")
    if current is not None:
        out.append(f"end {word}")


def _page_of(event, number: int):
    pages = event.get("pages") if isinstance(event, dict) else None
    return pages[number] if isinstance(pages, list) and 0 <= number < len(pages) else None


def _list_lines(value, cl, depth: int) -> list:
    """The lines of the list at `cl.path`. The walker skips entries that are not commands (and says so);
    printing only what it kept would lose them, so a list with a skipped entry is a `raw list` of the
    file's own entries."""
    original = value
    for step in cl.path:
        original = original[step]
    if isinstance(original, list) and len(original) == len(cl.records):
        return print_commands(blocks.lift(cl.records), depth)
    return _raw_list(original, depth)


def list_owner(name: str, value, cl) -> tuple:
    """(id, name, page) of the event, common event or troop that the list `cl` belongs to, as the printer
    writes them in the headings; `page` counts from 1 and is None for a common event."""
    if name == "CommonEvents.json":
        owner, index, page = value[cl.path[0]], cl.path[0], None
    elif name == "Troops.json":
        owner, index, page = value[cl.path[0]], cl.path[0], cl.path[2] + 1
    else:
        owner, index, page = value["events"][cl.path[1]], cl.path[1], cl.path[3] + 1
    return _id(owner, index), _name(owner), page


def print_list(value, cl, depth: int = 0) -> list:
    """The lines of one command list of the parsed file `value`, exactly as `print_file` writes them."""
    return _list_lines(value, cl, depth)


def _id(owner, index: int) -> int:
    ident = owner.get("id") if isinstance(owner, dict) else None
    return ident if type(ident) is int else index


def _name(owner) -> str:
    name = owner.get("name") if isinstance(owner, dict) else None
    return name if isinstance(name, str) else ""


# --------------------------------------------------------------------------------------------
# One command list
# --------------------------------------------------------------------------------------------

def print_commands(lifted: blocks.Lifted, depth: int = 0) -> list:
    """The lines of one command list, indented `depth` levels. A list that was kept raw, or that holds
    something the lines cannot say exactly, is a `raw list`."""
    records = blocks.lower(lifted)
    if lifted.raw or not _exact(lifted.nodes, 0):
        return _raw_list(records, depth)
    out: list = []
    _nodes(lifted.nodes, depth, out)
    return out


def node_lines(node, depth: int = 0) -> list:
    """The lines of one node of a lifted list (a command, a block with everything in it, a raw record), exactly
    as `print_commands` writes them inside the list. For the explorer's source map."""
    out: list = []
    _nodes([node], depth, out)
    return out


def _exact(nodes: Iterable, depth: int) -> bool:
    """Can every node be written on lines and read back to the very same records? A raw node must sit where
    the structure puts it and have the standard key order; the rest of the tree is exact by construction."""
    for node in nodes:
        if node.parameters is None:                         # no "parameters" key: `null` would say another thing
            return False
        if isinstance(node, blocks.Raw):
            if node.indent != depth or not _standard_keys(node.source):
                return False
        elif isinstance(node, blocks.Command):
            if any(params is None for params in node.continuation):
                return False
        else:
            if node.end is None or any(s.parameters is None for s in node.sections):
                return False
            if not _exact(node.head, depth + 1) or not all(_exact(s.body, depth + 1) for s in node.sections):
                return False
    return True


def _standard_keys(source) -> bool:
    return source is None or list(source)[:3] == ["code", "indent", "parameters"]


def _raw_list(records: list, depth: int) -> list:
    pad = INDENT * depth
    out = [f"{pad}raw list"]
    for record in records:
        out.append(f"{pad}{INDENT}{_record_line(record)}")
    out.append(f"{pad}end raw list")
    return out


def _record_line(record: dict) -> str:
    """`CODE INDENT PARAMS @{extras}` when the record has the standard keys in the standard order, the whole
    record as one JSON object otherwise (another key order, a missing key): exact either way."""
    if not isinstance(record, dict):                        # an entry the walker would have skipped
        return _json(record, compact=True)
    keys = list(record)
    if (keys[:3] == ["code", "indent", "parameters"] and type(record["code"]) is int
            and type(record["indent"]) is int):
        return f"{record['code']} {record['indent']} {_json(record['parameters'])}" + _extras(
            [(k, record[k]) for k in keys[3:]])
    return _json(record, compact=True)


def _nodes(nodes: Iterable, depth: int, out: list) -> None:
    pad = INDENT * depth
    for node in nodes:
        if isinstance(node, blocks.Raw):
            out.append(pad + _raw(node.code, node.parameters, _source_extras(node.source)))
        elif isinstance(node, blocks.Command) and node.code == 205 \
                and routes.say_route(node.parameters, node.continuation) is not None:
            head, *body, end = routes.say_route(node.parameters, node.continuation)
            out.append(pad + head + _extras(node.extra))
            out.extend(pad + INDENT + line for line in body)
            out.append(pad + end)
        elif isinstance(node, blocks.Command) and node.code == 302 \
                and shops.say_shop(node.parameters, node.continuation) is not None:
            head, *body, end = shops.say_shop(node.parameters, node.continuation)
            out.append(pad + head + _extras(node.extra))
            out.extend(pad + INDENT + line for line in body)
            out.append(pad + end)
        elif isinstance(node, blocks.Command) and _text_head(node):
            out.append(pad + forms.TEXT_HEADS[node.code] + _extras(node.extra))
            for params in [node.parameters, *node.continuation]:
                out.append(pad + INDENT + f"|{params[0]}|")
        elif isinstance(node, blocks.Command):
            friendly = forms.say(node.code, node.parameters)
            out.append(pad + (friendly + _extras(node.extra) if friendly else
                              _raw(node.code, node.parameters, node.extra)))
            for params in node.continuation:
                out.append(pad + INDENT + _continuation(node.code, params))
        else:
            _block(node, depth, out)


def _text_head(node: blocks.Command) -> bool:
    """A Comment or Script whose every line can be a text line: the head's own line is the first one."""
    return (node.code in forms.TEXT_HEADS and _is_text_line(node.parameters)
            and all(_is_text_line(p) for p in node.continuation))


def _block(node: blocks.Block, depth: int, out: list) -> None:
    pad = INDENT * depth
    rule = table.block_rule(node.code, node.parameters)
    friendly = forms.say(node.code, node.parameters)
    out.append(pad + (friendly + _extras(node.extra) if friendly else _raw(node.code, node.parameters, node.extra)))
    if rule.head_body:
        _nodes(node.head, depth + 1, out)
    choices = node.parameters[0] if node.code == 102 else ()
    answer = 0
    for section in node.sections:
        word = None
        if section.code == 402:                             # "When [choice]": [index, the choice's text]
            p = section.parameters
            if (isinstance(p, list) and len(p) == 2 and type(p[0]) is int and p[0] == answer
                    and answer < len(choices) and same_json(p[1], choices[answer])):
                word = f"when {answer}"
            answer += 1
        elif section.parameters == []:
            word = _SECTION_WORDS.get(section.code)
        if word is not None:
            out.append(pad + word + _extras(section.extra))
        else:
            out.append(pad + _raw(section.code, section.parameters, section.extra))
        _nodes(section.body, depth + 1, out)
    closer = _CLOSER_WORDS[rule.closer]
    out.append(pad + (closer if node.end == [] else _raw(rule.closer, node.end, ())))


def _continuation(head_code: int, params) -> str:
    code = table.CONTINUATIONS[head_code]
    if code in _TEXT_CONTINUATIONS and _is_text_line(params):
        return f"|{params[0]}|"
    return _raw(code, params, ())


def _is_text_line(params) -> bool:
    """One string with nothing in it that a line cannot hold: no line break (of any kind) and no other control
    character. It may hold pipes, spaces at both ends, backslashes and words that look like commands."""
    if not (isinstance(params, list) and len(params) == 1 and type(params[0]) is str):
        return False
    return not any(unicodedata.category(ch) in ("Cc", "Zl", "Zp", "Cs") for ch in params[0])


# --------------------------------------------------------------------------------------------
# Small pieces
# --------------------------------------------------------------------------------------------

def _raw(code: int, params, extra) -> str:
    return f"raw {code} {_json(params)}" + _extras(extra)


def _extras(extra) -> str:
    """` @{...}`: the keys beyond code, indent and parameters, in the order the file had them."""
    return f" @{_json(dict(extra), compact=True)}" if extra else ""


def _source_extras(source) -> tuple:
    if source is None:
        return ()
    return tuple((k, v) for k, v in source.items() if k not in ("code", "indent", "parameters"))
