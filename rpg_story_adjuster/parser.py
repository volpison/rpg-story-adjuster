"""Text to records: the reader of the readable form (docs/technical/syntax.md, version 1). Pure.

`parse_text` reads the text of one data file (what `print` writes) and gives back, for every event page, common
event or troop page in it, the records of its command list. `parse_commands` reads the lines of one list.
Nothing here touches a file or a project: the records are values, and what to do with them (compare, patch,
write) is for the code that calls this.

The rule behind all of it is the printer's, turned around: **accept only what the printer could have written**,
plus the documented freedoms (blank lines, `#` comment lines, any indentation, LF or CRLF line ends, spaces
after the last `|` of a text line). Anything else is refused with the line and column where it stopped, in
words that say what to do, and *no* records are returned for the file: never a partial list.

Three things keep "could have written" honest:

  * A friendly line, a movement route and a shop are read with the same tables the printer uses and then
    *said again*; the line must be exactly what the printer would write for what it read (so `wait 05`,
    or a route command with another spacing, is refused with the line to write instead).
  * Blocks follow the command table's rules: a section or closer must belong to the block that is open, in
    order, and a block must be complete before it is closed. The empty line that ends every body is not
    written in the text; it is derived here, and the indent of every record comes from where it stands.
  * A `raw` line can only be a command the printer left raw: a code with no words, a command whose
    parameters the words cannot say, or a structure line with parameters the keyword cannot say.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from . import forms, routes, shops
from .patch import same_json
from .commands import table
from .textformat import BASE_WORD, FORMAT, HEADER, VERSION
from .textjson import STRICT

_NUMBER = r"(0|[1-9][0-9]*)"
_SECTIONS = {"else": 411, "when cancel": 403, "if win": 601, "if escape": 602, "if lose": 603}
_CLOSERS = {"end if": 412, "end loop": 413, "end choices": 404, "end battle": 604}
_CLOSER_WORDS = {code: word for word, code in _CLOSERS.items()}
_SECTION_BY_CODE = {code: word for word, code in _SECTIONS.items()}
_TEXT_HEADS = frozenset({101, 105, 108, 355, 357})          # heads whose continuation lines can be `|text|`
_STRUCTURE = frozenset({402, 403, 404, 411, 412, 413, 601, 602, 603, 604})
_CONTINUATION_CODES = frozenset(table.CONTINUATIONS.values())
_RESERVED = ("code", "indent", "parameters")
_BAD_IN_TEXT = ("Cc", "Zl", "Zp", "Cs")


class ParseError(ValueError):
    """The text is not one the printer could have written. `line` and `column` count from 1."""

    def __init__(self, message: str, line: int, column: int = 1) -> None:
        super().__init__(f"line {line}, column {column}: {message}")
        self.message, self.line, self.column = message, line, column


@dataclass(frozen=True)
class ParsedList:
    """One command list of the text. `owner` is "event", "common event" or "troop"; `page` counts from 1 (None
    for a common event); `line` is the line of its heading; `records` are the list's command records."""
    owner: str
    owner_id: int
    owner_name: str
    page: int | None
    line: int
    records: list


@dataclass(frozen=True)
class ParsedFile:
    name: str
    lists: list
    base: str | None = None     # the `#! base sha256:...` line: the fingerprint of the event logic it was printed from


@dataclass(frozen=True)
class _Line:
    no: int                     # line number, from 1
    text: str                   # without the indentation
    col: int                    # the column of text[0], from 1


# --------------------------------------------------------------------------------------------
# Lines and JSON
# --------------------------------------------------------------------------------------------

def _prepare(raw_lines, first: int) -> list:
    """The lines that carry meaning: no blanks, no `#` comments; indentation and the CR of CRLF taken off."""
    out = []
    for no, raw in enumerate(raw_lines, first):
        if raw.endswith("\r"):
            raw = raw[:-1]
        text = raw.lstrip(" \t")
        if text == "" or text.startswith("#"):
            continue
        col = len(raw) - len(text) + 1
        if not text.startswith("|") and text != text.rstrip(" \t"):
            raise ParseError("remove the spaces at the end of this line", no, col + len(text.rstrip(" \t")))
        out.append(_Line(no, text, col))
    return out


def _json_at(ln: _Line, pos: int):
    """`(value, end)` for the JSON value that starts at `ln.text[pos]`."""
    try:
        return STRICT.raw_decode(ln.text, pos)
    except json.JSONDecodeError as error:
        raise ParseError(f"this is not valid JSON ({error.msg}); write the parameters as JSON, as `print` does",
                         ln.no, ln.col + error.pos) from None
    except ValueError as error:
        raise ParseError(f"this is not valid JSON ({error})", ln.no, ln.col + pos) from None


def _extras(ln: _Line, pos: int) -> tuple:
    """The `(key, value)` pairs of the ` @{...}` that must be all that is left of the line from `pos`."""
    rest = ln.text[pos:]
    if rest == "":
        return ()
    if not rest.startswith(" @{"):
        raise ParseError(f"unexpected text after the command: {rest.strip()!r}. Nothing may follow a command "
                         "except extra keys written as ` @{...}`", ln.no, ln.col + pos + 1)
    obj, end = _json_at(ln, pos + 2)
    if end != len(ln.text):
        raise ParseError("nothing may follow the extra keys", ln.no, ln.col + end)
    if not obj:
        raise ParseError("the extra keys are empty; leave them out", ln.no, ln.col + pos + 2)
    for key in obj:
        if key in _RESERVED:
            raise ParseError(f"{key!r} is not an extra key; it is part of the command itself", ln.no, ln.col + pos + 2)
    return tuple(obj.items())


def _is_one_text(params) -> bool:
    """Parameters that the printer writes as a text line: one string with nothing a line cannot hold."""
    return (isinstance(params, list) and len(params) == 1 and type(params[0]) is str
            and _bad_char(params[0]) is None)


def _int(digits: str, line: int, column: int) -> int:
    """A whole number written in the text. Python refuses to turn thousands of digits into a number; that is a
    mistake in the text like any other, with its place."""
    try:
        return int(digits)
    except ValueError:
        raise ParseError("this number has far too many digits to be a number of the game", line, column) from None


def _bad_char(text: str):
    return next((i for i, ch in enumerate(text) if unicodedata.category(ch) in _BAD_IN_TEXT), None)


# --------------------------------------------------------------------------------------------
# One command list
# --------------------------------------------------------------------------------------------

class _Frame:
    __slots__ = ("rule", "params", "line", "next", "answers", "body_open")

    def __init__(self, rule, params, line: _Line) -> None:
        self.rule, self.params, self.line = rule, params, line
        self.next = 0                       # the index of the first section that may still come
        self.answers = 0                    # the "When [choice]" lines so far
        self.body_open = rule.head_body     # a body whose empty line is still to be written


class _ListReader:
    def __init__(self, lines: list) -> None:
        self.lines = lines
        self.out: list = []
        self.stack: list = []
        self.cont = None                    # the code of the last command that has continuation lines
        self.pending = None                 # a `comment` or `script` head still waiting for its first text line
        self.sub = None                     # an open movement route or shop: [kind, head line, head, body, end]
        self.sub_extras: tuple = ()
        self.head_index = 0                 # where the last text head is in `out`

    # ---- helpers ----------------------------------------------------------------------------
    def emit(self, code: int, params, extras=(), indent=None) -> None:
        record = {"code": code, "indent": len(self.stack) if indent is None else indent, "parameters": params}
        record.update(extras)
        self.out.append(record)

    def close_body(self) -> None:
        frame = self.stack[-1]
        if frame.body_open:
            self.emit(0, [])
            frame.body_open = False

    def need_body(self, ln: _Line) -> None:
        """A command goes into a body: not between a `show choices` or `battle` line and its first part."""
        if self.stack and not self.stack[-1].body_open:
            self.fail(ln, "a command cannot stand here: it belongs inside one of the parts of the block above "
                      "(`when N`, `when cancel`, `if win` ...). Write that part first")

    def fail(self, ln: _Line, message: str, at: int = 0):
        raise ParseError(message, ln.no, ln.col + at)

    # ---- the list -----------------------------------------------------------------------------
    def read(self) -> list:
        if self.lines and self.lines[0].text == "raw list":
            return self.read_raw_list()
        for ln in self.lines:
            self.line(ln)
        if self.sub is not None:
            self.fail(self.sub[1], f"this {self.sub[0]} is never closed; end it with `{self.sub[4]}`")
        self.check_pending(None)
        if self.stack:
            frame = self.stack[-1]
            self.fail(frame.line, "this block is never closed; end it with "
                      f"`{_CLOSER_WORDS[frame.rule.closer]}`")
        self.emit(0, [], indent=0)
        return self.out

    def check_pending(self, ln) -> None:
        if self.pending is not None:
            head = self.pending
            self.pending = None
            self.fail(head, f"`{head.text.split(' ')[0]}` needs its text on the lines below it, each between pipes "
                      "(`|like this|`)")

    def line(self, ln: _Line) -> None:
        text = ln.text
        if self.sub is not None:
            self.sub_line(ln)
            return
        if text.startswith("|"):
            self.text_line(ln)
            return
        self.check_pending(ln)
        if text == "raw list":
            self.fail(ln, "`raw list` must be the whole list: it can only be the first line of a page")
        if text.startswith(routes.HEAD + " "):
            self.begin_sub("movement route", ln, routes.unsay_head(text), routes.END, 5)
        elif text.startswith(shops.HEAD + " "):
            self.begin_sub("shop", ln, shops.unsay_head(text), shops.END, 1)
        elif text == "raw" or text.startswith("raw "):
            self.raw_line(ln)
        else:
            head = forms.unsay_text_head(text)
            if head is not None:
                self.text_head(ln, *head)
                return
            friendly = forms.unsay(text)
            if friendly is not None:
                self.friendly_line(ln, *friendly)
            else:
                self.word_line(ln)

    # ---- movement routes and shops ------------------------------------------------------------------
    def begin_sub(self, kind: str, ln: _Line, head, end: str, rest_at: int) -> None:
        self.need_body(ln)
        if head is None:
            self.fail(ln, f"this is not a {kind} heading. Write it as `print` does: "
                      + ("`set movement route character=-1 repeat=false skippable=false wait=true`"
                         if kind == "movement route" else "`shop purchase_only=false`"))
        self.cont = None
        self.sub = [kind, ln, head, [], end]
        rest = head[rest_at]
        self.sub_extras = _extras(ln, len(ln.text) - len(rest))

    def sub_line(self, ln: _Line) -> None:
        kind, head_ln, head, body, end = self.sub
        if ln.text != end:
            body.append(ln)
            return
        self.sub = None
        if kind == "movement route":
            character, repeat, skippable, wait, list_last, rest = head
            commands = []
            for line in body:
                command = routes.unsay_command(line.text)
                if command is None:
                    self.fail(line, "this is not a movement route command. Write one of the editor's words "
                              "(`move down`, `wait 30`, `switch ON 5` ...), or `raw` and the command as JSON")
                commands.append(command)
            params, conts = routes.build(character, repeat, skippable, wait, list_last, commands)
            wanted = routes.say_route(params, conts)
            code, cont_code = 205, 505
        else:
            purchase_only, rest = head
            if not body:
                self.fail(ln, "a shop sells at least one item: write `item N`, `weapon N` or `armor N` above this line")
            goods = []
            for line in body:
                good = shops.unsay_good(line.text)
                if good is None:
                    self.fail(line, "this is not an item for sale. Write `item N`, `weapon N` or `armor N`, "
                              "with `price=N` for a price of its own")
                goods.append(good)
            params, conts = shops.build(purchase_only, goods)
            wanted = shops.say_shop(params, conts)
            code, cont_code = 302, 605
        if wanted is None:
            self.fail(head_ln, f"this {kind} cannot be written in this form; it has to be a `raw` command")
        shown = [head_ln.text[:len(head_ln.text) - len(rest)], *(line.text for line in body), end]
        for want, got, where in zip(wanted, shown, [head_ln, *body, ln]):
            if want != got:
                self.fail(where, f"this line is not written the way the tool writes it; write: {want}")
        self.emit(code, params, self.sub_extras)
        for cont in conts:
            self.emit(cont_code, cont)
        self.cont = None

    # ---- text lines ---------------------------------------------------------------------------------
    def text_head(self, ln: _Line, code: int, rest: str) -> None:
        self.need_body(ln)
        extras = _extras(ln, len(ln.text) - len(rest))
        self.emit(code, [None], extras)
        self.head_index = len(self.out) - 1
        self.cont, self.pending = code, ln

    def text_line(self, ln: _Line) -> None:
        text = ln.text.rstrip(" ")
        if len(text) < 2 or not text.endswith("|"):
            self.fail(ln, "a text line must end with a pipe, `|like this|` (spaces may follow the last pipe)",
                      len(text))
        if self.cont not in _TEXT_HEADS:
            self.fail(ln, "a text line must come right after the command it belongs to (`show text`, `comment`, "
                      "`script` or a plugin command)")
        inner = text[1:-1]
        bad = _bad_char(inner)
        if bad is not None:
            self.fail(ln, "a text line cannot hold a tab, a line break or another control character; write the "
                      "line as `raw` and its JSON instead", 1 + bad)
        if self.pending is not None:
            self.out[self.head_index]["parameters"] = [inner]
            self.pending = None
        else:
            self.emit(table.CONTINUATIONS[self.cont], [inner])

    # ---- raw lines ------------------------------------------------------------------------------------
    def raw_line(self, ln: _Line) -> None:
        m = re.match(r"raw (-?[1-9][0-9]*) ", ln.text)
        if not m:
            self.fail(ln, "after `raw` comes the command's number, then its parameters as JSON "
                      "(`raw 9001 [1, \"x\"]`)", 4)
        code = _int(m.group(1), ln.no, ln.col + 4)
        params, end = _json_at(ln, m.end())
        extras = _extras(ln, end)
        frame = self.stack[-1] if self.stack else None
        if code in _CONTINUATION_CODES:
            if self.pending is not None or self.cont is None or table.CONTINUATIONS[self.cont] != code:
                self.fail(ln, f"`raw {code}` continues another command, and the command above this line is not one "
                          "that it continues")
            if extras:
                self.fail(ln, "a continuation line cannot have extra keys", end)
            if self.cont in _TEXT_HEADS and _is_one_text(params):
                self.fail(ln, f"this line is text; write it as `|{params[0]}|`")
            self.emit(code, params)
            return
        self.check_pending(ln)
        if frame is not None and code == frame.rule.closer:
            if extras:
                self.fail(ln, "the end of a block cannot have extra keys", end)
            if params == []:
                self.has_words(ln, _CLOSER_WORDS[code])
            self.end(ln, code, params)
        elif frame is not None and any(s.code == code for s in frame.rule.sections):
            word = self.section_word(frame, code, params)
            if word is not None:
                self.has_words(ln, word)
            self.section(ln, code, params, extras)
        elif code in _STRUCTURE:
            self.fail(ln, f"`raw {code}` belongs to a block that is not open here")
        else:
            wanted = forms.say(code, params)
            if wanted is not None:
                self.has_words(ln, wanted)
            self.command(ln, code, params, extras, unknown=table.coverage_of(code) == "unknown")

    def has_words(self, ln: _Line, wanted: str) -> None:
        """A `raw` line for something the text has words for: the printer writes it with the words."""
        self.fail(ln, f"this command has words; write it as `{wanted}` (a `raw` line is only for what the words "
                  "cannot say)")

    def section_word(self, frame: _Frame, code: int, params):
        """The word the printer writes for this section of the open block, or None if it writes `raw`."""
        if code == 402:
            choices = frame.params[0]
            if (isinstance(params, list) and len(params) == 2 and type(params[0]) is int
                    and params[0] == frame.answers and params[0] < len(choices) and same_json(params[1], choices[params[0]])):
                return f"when {params[0]}"
            return None
        return _SECTION_BY_CODE.get(code) if params == [] else None

    # ---- friendly lines ---------------------------------------------------------------------------------
    def friendly_line(self, ln: _Line, code: int, params, rest: str) -> None:
        body = ln.text[:len(ln.text) - len(rest)]
        if forms.say(code, params) != body:
            wanted = forms.say(code, params)
            self.fail(ln, "this line is not written the way the tool writes it"
                      + (f"; write: {wanted}" if wanted else "; use `raw` and the parameters as JSON"))
        extras = _extras(ln, len(body))
        if code in _CONTINUATION_CODES or code in _STRUCTURE or code == 0:
            self.fail(ln, "this line cannot stand here")
        self.command(ln, code, params, extras)

    def command(self, ln: _Line, code: int, params, extras, unknown: bool = False) -> None:
        self.need_body(ln)
        self.emit(code, params, extras)
        self.cont = code if code in table.CONTINUATIONS else None
        rule = None if unknown else table.block_rule(code, params)
        if rule is not None:
            self.stack.append(_Frame(rule, params, ln))

    # ---- the words of blocks -------------------------------------------------------------------------------
    def word_line(self, ln: _Line) -> None:
        text, _, rest = ln.text.partition(" @")
        m = re.fullmatch(rf"when {_NUMBER}", text)
        if text in _CLOSERS:
            if rest:
                self.fail(ln, "the end of a block cannot have extra keys", len(text))
            self.end(ln, _CLOSERS[text], [])
        elif text in _SECTIONS:
            self.section(ln, _SECTIONS[text], [], _extras(ln, len(text)) if rest else ())
        elif m:
            self.answer(ln, _int(m.group(1), ln.no, ln.col + 5), _extras(ln, len(text)) if rest else ())
        else:
            self.fail(ln, "this line is not a command the tool knows. Check the spelling against the documented "
                      "words, or write the command as `raw`, its number and its parameters as JSON")

    def answer(self, ln: _Line, n: int, extras) -> None:
        frame = self.stack[-1] if self.stack else None
        if frame is None or frame.rule.closer != 404:
            self.fail(ln, f"`when {n}` belongs inside `show choices`")
        choices = frame.params[0]
        if n != frame.answers or n >= len(choices):
            self.fail(ln, f"this should be `when {frame.answers}`: the answers come in order, one for each choice "
                      f"({len(choices)} here)", 5)
        self.section(ln, 402, [n, choices[n]], extras)

    def section(self, ln: _Line, code: int, params, extras) -> None:
        self.cont = None
        frame = self.stack[-1] if self.stack else None
        j = None
        if frame is not None:
            for i in range(frame.next, len(frame.rule.sections)):
                if frame.rule.sections[i].code == code:
                    j = i
                    break
                if not frame.rule.sections[i].optional:
                    break
        if j is None:
            self.fail(ln, "this part does not belong here: it is out of order, repeated, or the block that is open "
                      "does not have it")
        self.close_body()
        self.emit(code, params, extras, indent=len(self.stack) - 1)
        frame.next = j + 1
        frame.body_open = True
        if code == 402:
            frame.answers += 1

    def end(self, ln: _Line, code: int, params) -> None:
        self.cont = None
        frame = self.stack[-1] if self.stack else None
        if frame is None or frame.rule.closer != code:
            self.fail(ln, f"`{_CLOSER_WORDS.get(code, 'end')}` closes a block that is not open here")
        missing = [s for s in frame.rule.sections[frame.next:] if not s.optional]
        if missing:
            self.fail(ln, f"this block is not complete: its part {missing[0].code} has not been written "
                      "(a `show choices` needs a `when N` for each choice)")
        self.close_body()
        self.stack.pop()
        self.emit(code, params)

    # ---- raw list ----------------------------------------------------------------------------------------------
    def read_raw_list(self) -> list:
        lines = self.lines
        if len(lines) < 2 or lines[-1].text != "end raw list":
            self.fail(lines[0], "this `raw list` is never closed; end it with `end raw list`")
        for ln in lines[1:-1]:
            if ln.text == "end raw list":
                self.fail(ln, "`end raw list` can only be the last line of the page")
            self.out.append(self.record(ln))
        return self.out

    def record(self, ln: _Line):
        m = re.match(rf"(-?{_NUMBER}) (-?{_NUMBER}) ", ln.text)
        if not m:
            value, end = _json_at(ln, 0)
            if end != len(ln.text):
                self.fail(ln, "nothing may follow the record", end)
            return value
        params, end = _json_at(ln, m.end())
        record = {"code": _int(m.group(1), ln.no, ln.col), "indent": _int(m.group(3), ln.no, ln.col + m.start(3)),
                  "parameters": params}
        record.update(_extras(ln, end))
        return record


def parse_commands(lines, first_line: int = 1) -> list:
    """The records of one command list, from its printed lines (a list of strings, at any indentation)."""
    return _ListReader(_prepare(lines, first_line)).read()


# --------------------------------------------------------------------------------------------
# A file
# --------------------------------------------------------------------------------------------

def _heading(ln: _Line, word: str):
    """`(id, name)` of a heading such as `event 12 "EV012"`, or None if the line is not one."""
    m = re.match(rf"{word} {_NUMBER} \"", ln.text)
    if not m:
        return None
    start = m.end() - 1
    name, end = _json_at(ln, start)
    if end != len(ln.text):
        raise ParseError("nothing may follow the name", ln.no, ln.col + end)
    return _int(m.group(1), ln.no, ln.col + len(word) + 1), name


def parse_text(text: str) -> ParsedFile:
    """The command lists of the text of one data file. Raises `ParseError` (with the line and column) for
    anything the printer could not have written; no list is returned unless the whole text is right."""
    raw_lines = text.split("\n")
    if raw_lines and raw_lines[-1] == "":
        raw_lines.pop()
    if text.startswith("﻿"):
        raise ParseError("the file starts with a byte order mark; save it as UTF-8 without BOM", 1, 1)
    first = raw_lines[0].rstrip("\r") if raw_lines else ""
    if first != HEADER:
        m = re.fullmatch(rf"#! {FORMAT} ([0-9]+)", first)
        if m and (len(m.group(1)) > 9 or int(m.group(1)) > VERSION):
            raise ParseError(f"this text is version {m.group(1)}, newer than this tool reads (version {VERSION}); "
                             "update the tool", 1, 1)
        raise ParseError(f"this is not a story text: the first line must be `{HEADER}`", 1, 1)
    base = None
    second = raw_lines[1].rstrip("\r") if len(raw_lines) > 1 else ""
    if second == BASE_WORD or second.startswith(BASE_WORD + " "):
        found = re.fullmatch(rf"{BASE_WORD} (sha256:[0-9a-f]{{64}})", second)
        if not found:
            raise ParseError("this base line is damaged. Leave it exactly as `print` wrote it (or delete the whole "
                             "line: the text can then still be checked, but not applied)", 2, 1)
        base = found.group(1)
    lines = _prepare(raw_lines[1:], 2)
    pos = 0

    def take():
        nonlocal pos
        if pos >= len(lines):
            raise ParseError("the text ends before `end file`", len(raw_lines), 1)
        pos += 1
        return lines[pos - 1]

    ln = take()
    if not ln.text.startswith("file "):
        raise ParseError("the second line of the text must be `file \"Name.json\"`", ln.no, ln.col)
    if not ln.text.startswith('file "'):
        raise ParseError("write the file's name as a JSON string: `file \"Map014.json\"`", ln.no, ln.col + 5)
    name, end = _json_at(ln, 5)
    if end != len(ln.text):
        raise ParseError("write the file's name as a JSON string: `file \"Map014.json\"`", ln.no, ln.col + 5)
    owner = "common event" if name == "CommonEvents.json" else "troop" if name == "Troops.json" else "event"
    parsed: list = []
    owners: set = set()
    while True:
        ln = take()
        if ln.text == "end file":
            break
        found = _heading(ln, owner)
        if found is None:
            raise ParseError(f"expected `{owner} N \"name\"` or `end file`", ln.no, ln.col)
        owner_id, owner_name = found
        if (owner, owner_id) in owners:
            raise ParseError(f"this {owner} appears twice in the text; write each one once, with all its pages",
                             ln.no, ln.col)
        owners.add((owner, owner_id))
        if owner == "common event":
            region = _region(lines, pos, "end common event", ln)
            pos += len(region) + 1
            _add(parsed, owner, owner_id, owner_name, None, ln, region)
            continue
        last, pages = 0, 0
        while True:
            page = take()
            if page.text == f"end {owner}":
                break
            m = re.fullmatch(rf"page {_NUMBER}", page.text)
            if not m or _int(m.group(1), page.no, page.col + 5) <= last:
                raise ParseError(f"expected `page N` (with N larger than the page before) or `end {owner}`",
                                 page.no, page.col)
            last = _int(m.group(1), page.no, page.col + 5)
            region = _region(lines, pos, "end page", page)
            pos += len(region) + 1
            _add(parsed, owner, owner_id, owner_name, last, page, region)
            pages += 1
        if pages == 0:
            raise ParseError(f"this {owner} has no pages; the text only has events that have a command list",
                             ln.no, ln.col)
    if pos != len(lines):
        extra = lines[pos]
        raise ParseError("nothing may come after `end file`", extra.no, extra.col)
    return ParsedFile(name, parsed, base)


def _region(lines: list, pos: int, end: str, opened: _Line) -> list:
    """The lines from `pos` up to (not including) the line `end`."""
    for i in range(pos, len(lines)):
        if lines[i].text == end:
            return lines[pos:i]
    raise ParseError(f"this is never closed; end it with `{end}`", opened.no, opened.col)


def _add(parsed: list, owner: str, owner_id: int, owner_name: str, page, head: _Line, region: list) -> None:
    parsed.append(ParsedList(owner, owner_id, owner_name, page, head.no, _ListReader(region).read()))
