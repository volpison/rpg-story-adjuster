"""Command lists as blocks: `lift` records into a tree, `lower` the tree back into records.

A list of records is flat (what the file says). The tree is the structure those records express: a branch
with its bodies, a choice with its branches, a command with its continuation lines. It is derived from the
records and the block rules in the command table, and it is never the only place the data lives.

What the tree stores, and what it does not
  * `indent` is **derived** from the depth, never stored. `lower` computes it. (The one exception is
    `Raw`, which keeps the indent it had.)
  * Every number, string and flag in `parameters` is the one in the file. Nothing is added or defaulted.
  * A key beyond code, indent and parameters (an editor plugin writes `"collapsed": true`) is kept in the
    node's `extra` and written back after the three standard keys. A record whose keys come in another
    order, or that has such keys where the tree keeps none (a continuation line or an end), does not give
    itself back, so its list is kept raw.
  * The empty line that ends every body (code 0, at the body's indent: the end of the list, the end of a
    branch, of a choice's answer ...) is structure: `lower` writes it, so an empty body is just no nodes.

Never guess
  `lift` checks its own work: it lowers the tree and compares the result with the records it was given.
  If anything differs (a body that does not follow the table's rules, an indent that the structure does
  not give, a stray continuation line, a missing end), the **whole list is kept as raw nodes**, each with
  its code, indent and parameters as they were, and `Lifted.raw` says so. A raw list lowers to exactly
  what it was. So `lower(lift(records))` equals the records for every list, which is gate R2 of
  docs/technical/pipeline.md; how many lists fall back to raw is a number the corpus check reports.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from .commands import table
from .patch import same_json

# --------------------------------------------------------------------------------------------
# The nodes
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Raw:
    """A command kept exactly as it was: code, indent and parameters (None: the file has no parameters key)."""
    code: int
    indent: int
    parameters: list | None
    source: Any = field(default=None, compare=False, repr=False)   # the dict as the file has it, key order included


@dataclass(frozen=True)
class Command:
    """One command, with the lines that continue it (their code is table.CONTINUATIONS[code]).

    `continuation` holds the parameters of each continuation line, in order. `extra` holds the (key, value)
    pairs of any key beyond code, indent and parameters (an editor plugin writes "collapsed": true on
    folded blocks); they come back after the three standard keys, in the order the file had them."""
    code: int
    parameters: list | None
    continuation: tuple = ()
    extra: tuple = ()


@dataclass(frozen=True)
class Section:
    """The part of a block that opens with its own record (Else, When [choice], If Win ...) and its body."""
    code: int
    parameters: list | None
    body: tuple = ()
    extra: tuple = ()


@dataclass(frozen=True)
class Block:
    """A command that opens a block: `head` is the body that follows the opener (branches and loops),
    `sections` the parts after it, and `end` the parameters of the closing record."""
    code: int
    parameters: list | None
    head: tuple = ()
    sections: tuple = ()
    end: list | None = None
    extra: tuple = ()


@dataclass(frozen=True)
class Lifted:
    """The result of `lift`: the nodes of one list, and whether the whole list had to be kept raw."""
    nodes: tuple
    raw: bool = False


class _Mismatch(Exception):
    """The records do not follow the rules; `lift` catches this and keeps the list raw."""


# --------------------------------------------------------------------------------------------
# lift: records -> nodes
# --------------------------------------------------------------------------------------------

def lift(records: Sequence) -> Lifted:
    """Lift the records of one command list. Never raises, never guesses: see the module text."""
    items = [(r.code, r.indent, r.parameters, tuple(getattr(r, "extra", ())), getattr(r, "source", None))
             for r in records]
    try:
        nodes = _Reader(items).list()
        if not same_json(_lower_nodes(nodes), [_source(item) for item in items]):
            raise _Mismatch("the nodes do not give the records back")
    except _Mismatch:
        return Lifted(tuple(Raw(code, indent, params, source) for code, indent, params, _, source in items), raw=True)
    return Lifted(nodes, raw=False)


class _Reader:
    def __init__(self, items: list) -> None:
        self.items = items
        self.i = 0

    def peek(self):
        return self.items[self.i] if self.i < len(self.items) else None

    def list(self) -> tuple:
        nodes = self.body(0)
        if self.i != len(self.items):
            raise _Mismatch("there are records after the end of the list")
        return nodes

    def body(self, indent: int) -> tuple:
        """The nodes at `indent`, up to the code 0 line that ends every body (the top of the list included).
        That line is what the editor shows as the empty line at the end of a block."""
        nodes = []
        while True:
            rec = self.peek()
            if rec is None:
                raise _Mismatch("the list stops inside a block")
            code, rec_indent = rec[0], rec[1]
            if rec_indent != indent:
                raise _Mismatch(f"command {code} is at indent {rec_indent}, expected {indent}")
            if code == 0:
                self.i += 1
                return tuple(nodes)
            nodes.append(self.node(indent))

    def node(self, indent: int):
        code, _, params, extra, source = self.items[self.i]
        if table.coverage_of(code) == "unknown":
            self.i += 1
            return Raw(code, indent, params, source)
        rule = table.block_rule(code, params)
        if rule is not None:
            return self.block(code, params, extra, rule, indent)
        self.i += 1
        if code in table.CONTINUATIONS:
            lines = []
            while True:
                nxt = self.peek()
                if nxt is None or nxt[0] != table.CONTINUATIONS[code] or nxt[1] != indent:
                    break
                if nxt[3]:
                    raise _Mismatch(f"continuation line {nxt[0]} has keys the tree does not keep")
                lines.append(nxt[2])
                self.i += 1
            return Command(code, params, tuple(lines), extra)
        if code in _STRUCTURE_ONLY:
            raise _Mismatch(f"command {code} is not at the place of a block's part")
        return Command(code, params, (), extra)

    def block(self, code: int, params, extra, rule, indent: int) -> Block:
        self.i += 1
        head = self.body(indent + 1) if rule.head_body else ()
        sections = []
        for spec in rule.sections:
            nxt = self.peek()
            if nxt is None or nxt[0] != spec.code or nxt[1] != indent:
                if spec.optional:
                    continue
                raise _Mismatch(f"command {code} lacks its part {spec.code}")
            self.i += 1
            sections.append(Section(spec.code, nxt[2], self.body(indent + 1), nxt[3]))
        nxt = self.peek()
        if nxt is None or nxt[0] != rule.closer or nxt[1] != indent:
            raise _Mismatch(f"command {code} lacks its end {rule.closer}")
        if nxt[3]:
            raise _Mismatch(f"the end {rule.closer} has keys the tree does not keep")
        self.i += 1
        return Block(code, params, head, tuple(sections), nxt[2], extra)


# Codes that only make sense inside a block or after a command that continues; met on their own, they mean
# that the list does not follow the rules.
_STRUCTURE_ONLY = frozenset(
    set(table.CONTINUATIONS.values()) | {402, 403, 404, 411, 412, 413, 601, 602, 603, 604})


# --------------------------------------------------------------------------------------------
# lower: nodes -> records
# --------------------------------------------------------------------------------------------

def lower(lifted: Lifted) -> list:
    """The records (as the dicts the file holds: code, indent, parameters) of a lifted list. The indent is
    computed from the depth and the empty line that ends each body is written here; a list that was kept
    raw comes back exactly as it was."""
    if lifted.raw:
        return [_record(n.code, n.indent, n.parameters, source=n.source) for n in lifted.nodes]
    return _lower_nodes(lifted.nodes)


def record_count(node) -> int:
    """How many records one node is made of (its own, its continuation lines, its sections and closer, and the empty
    line that ends each body). For the explorer's source map; `lower` writes exactly these."""
    out: list = []
    _lower_node(node, 0, out)
    return len(out)


def opens_with_body(node: Block) -> bool:
    """True if the block's opener is followed by a body of its own (a branch or loop), before any section."""
    return _opens_with_body(node)


def _lower_nodes(nodes: Sequence) -> list:
    out = []
    _lower_body(nodes, 0, out)
    return out


def _lower_body(nodes: Sequence, indent: int, out: list) -> None:
    for node in nodes:
        _lower_node(node, indent, out)
    out.append(_record(0, indent, []))                      # every body ends with its empty line


def _lower_node(node, indent: int, out: list) -> None:
    if isinstance(node, Raw):
        out.append(_record(node.code, node.indent, node.parameters, source=node.source))
    elif isinstance(node, Command):
        out.append(_record(node.code, indent, node.parameters, node.extra))
        for params in node.continuation:
            out.append(_record(table.CONTINUATIONS[node.code], indent, params))
    elif isinstance(node, Block):
        out.append(_record(node.code, indent, node.parameters, node.extra))
        if _opens_with_body(node):
            _lower_body(node.head, indent + 1, out)
        for section in node.sections:
            out.append(_record(section.code, indent, section.parameters, section.extra))
            _lower_body(section.body, indent + 1, out)
        out.append(_record(_closer_of(node), indent, node.end))
    else:
        raise TypeError(f"not a node: {node!r}")


def _opens_with_body(node: Block) -> bool:
    rule = table.block_rule(node.code, node.parameters)
    return rule is not None and rule.head_body


def _closer_of(node: Block) -> int:
    rule = table.block_rule(node.code, node.parameters)
    if rule is None:
        raise ValueError(f"command {node.code} with these parameters opens no block")
    return rule.closer


def _record(code: int, indent: int, params, extra: Sequence = (), source: Any = None) -> dict:
    if source is not None:                                  # a raw node comes back exactly as the file had it
        return dict(source)
    record = {"code": code, "indent": indent}
    if params is not None:
        record["parameters"] = params
    for key, value in extra:
        record[key] = value
    return record


def _source(item) -> dict:
    """What the file holds for this record: the dict itself when known, else the standard three keys."""
    code, indent, params, extra, source = item
    return source if source is not None else _record(code, indent, params, extra)
