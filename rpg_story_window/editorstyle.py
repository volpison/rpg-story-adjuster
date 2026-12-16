"""Colours and indentation for the text of a page (pure: no Qt). The window's highlighter and the editor's
Enter, Tab and Shift+Tab keys only ask this module what to do, so the rules can be tested without a screen.

The words come from `rpg_story_adjuster.editorwords.vocabulary()`, the same table the VS Code and Vim files are
generated from, so the built-in editor and the person's own editor colour the same words.

`classify(line)` gives the coloured parts of one line, as `Span(start, end, kind)`. It never fails: a line it does not
understand has no spans. A line is only coloured here; whether it is *right* is decided by the preview.

The canonical indentation (two spaces) is what the printer writes: `file` and `end file` are not indented, `event`,
`common event`, `troop` and `page` open a part, blocks (`if`, `loop`, `show choices`, ...) open one, `else` and
`when` divide one, `end ...` closes one, and the text lines `|...|` sit under the command that owns them."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from functools import lru_cache

from rpg_story_adjuster import editorwords

WIDTH = 2

# the commands whose lines of text (`|...|`) follow them, one level deeper (the printer's `TEXT_HEADS` and the
# commands with a text body); a test reads the printed corpus to keep this list honest
TEXT_COMMANDS = ("comment", "script", "show text", "show scrolling text", "plugin command")

_MESSAGE_CODE = re.compile(r"\\(?:[A-Za-z]+\[[0-9]*\]|[{}$.|!<>^\\])")
_STRING = re.compile(r'"(?:\\.|[^"\\])*"?')
_ARGUMENT = re.compile(r"(?<![\w-])[a-z][a-z0-9_]*(?==)")
_NUMBER = re.compile(r"(?<![\w.])-?[0-9]+(?!\w)")
_OPERATOR = re.compile(r"\.\.|==|>=|<=|!=|\+=|-=|\*=|/=|%=|=|<|>")
_IDENTIFIER = re.compile(r"(?<![\w-])[A-Za-z_][A-Za-z0-9_]*")
_EXTRAS = re.compile(r"\s(@\{.*\})\s*$")

KINDS = ("header", "comment", "textbar", "text", "code", "heading", "block", "flow", "command", "raw", "argument",
         "value", "word", "number", "string", "operator", "extras", "diff_added", "diff_removed", "diff_heading",
         "warning")


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str


@dataclass(frozen=True)
class Style:
    colour: str
    bold: bool = False
    italic: bool = False


# one table per theme: kind -> Style. Chosen to be readable on a white or a near-black background.
LIGHT = {
    "header": Style("#7a7a7a", italic=True), "comment": Style("#6a8a3a", italic=True),
    "textbar": Style("#a0a0a0"), "text": Style("#1f1f1f"), "code": Style("#b5651d", bold=True),
    "heading": Style("#7b2d8e", bold=True), "block": Style("#0b5cad", bold=True), "flow": Style("#0b5cad"),
    "command": Style("#1a6b4f", bold=True), "raw": Style("#b00020", bold=True), "argument": Style("#6b4e16"),
    "value": Style("#9a3b00"), "word": Style("#005f87"), "number": Style("#1750eb"), "string": Style("#a31515"),
    "operator": Style("#555555"), "extras": Style("#7a7a7a", italic=True),
    "diff_added": Style("#1a7f37", bold=True), "diff_removed": Style("#cf222e", bold=True),
    "diff_heading": Style("#0b5cad", bold=True), "warning": Style("#9a6700", bold=True),
}
DARK = {
    "header": Style("#8c8c8c", italic=True), "comment": Style("#7fb35a", italic=True),
    "textbar": Style("#707070"), "text": Style("#e6e6e6"), "code": Style("#e6a15c", bold=True),
    "heading": Style("#d28df0", bold=True), "block": Style("#6cb6ff", bold=True), "flow": Style("#6cb6ff"),
    "command": Style("#6fd3a8", bold=True), "raw": Style("#ff7b8a", bold=True), "argument": Style("#d9b36c"),
    "value": Style("#ffa066"), "word": Style("#7fd0f5"), "number": Style("#8fb4ff"), "string": Style("#f08a8a"),
    "operator": Style("#b0b0b0"), "extras": Style("#8c8c8c", italic=True),
    "diff_added": Style("#56d364", bold=True), "diff_removed": Style("#ff7b72", bold=True),
    "diff_heading": Style("#6cb6ff", bold=True), "warning": Style("#e3b341", bold=True),
}
THEMES = {"light": LIGHT, "dark": DARK}
BACKGROUND = {"light": "#ffffff", "dark": "#1e1e1e"}
FOREGROUND = {"light": "#1f1f1f", "dark": "#e6e6e6"}
# the tint behind a whole added or removed line of a preview (like the green and red of a Git diff)
SCROLLBAR = {"light": ("#f0f0f0", "#b4b4b4", "#8e8e8e"), "dark": ("#2b2b2b", "#686868", "#8c8c8c")}   # track, handle, hovered
GUTTER = {"light": ("#f3f3f3", "#8a8a8a"), "dark": ("#252526", "#858585")}      # background, numbers
WORD_TINT = {"light": {"added": "#abf2bc", "removed": "#ffc1ba"}, "dark": {"added": "#1f6b36", "removed": "#7d2a33"}}
DIFF_TINT = {"light": {"added": "#e6ffec", "removed": "#ffebe9"}, "dark": {"added": "#12361f", "removed": "#4a1e24"}}


CHOICES = ("auto", "light", "dark")


def resolve_theme(choice: str, window_is_dark: bool) -> str:
    """"light" or "dark" for a remembered choice ("auto" follows the desktop; anything unknown counts as auto)."""
    if choice in ("light", "dark"):
        return choice
    return "dark" if window_is_dark else "light"


def scrollbar_css(theme: str) -> str:
    """Style sheet text that draws the scrollbars of a coloured text with visible colours. Once a text has its own
    background, Qt no longer takes the scrollbars' look from the desktop, and in the dark theme they would vanish."""
    track, handle, hover = SCROLLBAR[theme]
    size = 14
    return (f"QScrollBar:vertical {{ background: {track}; width: {size}px; margin: 0; }}"
            f"QScrollBar:horizontal {{ background: {track}; height: {size}px; margin: 0; }}"
            f"QScrollBar::handle:vertical {{ background: {handle}; min-height: 28px; border-radius: 4px; margin: 2px; }}"
            f"QScrollBar::handle:horizontal {{ background: {handle}; min-width: 28px; border-radius: 4px; margin: 2px; }}"
            f"QScrollBar::handle:hover {{ background: {hover}; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: none; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: none; }"
            f"QAbstractScrollArea::corner {{ background: {track}; }}")


@lru_cache(maxsize=1)
def _tables() -> dict:
    vocab = editorwords.vocabulary()
    starts = {}
    for group, kind in (("headings", "heading"), ("blocks", "block"), ("flow", "flow"), ("commands", "command"),
                        ("raw", "raw")):
        for phrase in vocab[group]:
            starts.setdefault(phrase, kind)
    values = set(vocab["values"])
    phrases = sorted(vocab["words"], key=len, reverse=True)
    words = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(p) for p in phrases) + r")(?![\w-])")
    dividers = set(vocab["dividers"])
    opens = (set(vocab["openers"]) - dividers - {"file"}) | {"raw list"}
    closes = (set(vocab["closers"]) - {"end file"})
    return {"starts": starts, "ordered": sorted(starts, key=len, reverse=True), "values": values, "words": words,
            "dividers": dividers, "opens": opens, "closes": closes,
            "conditional": {w: tuple(f) for w, f in vocab["conditional_openers"].items()}}


def _first_phrase(text: str, candidates) -> str | None:
    for phrase in candidates:                                # longest first
        if text == phrase or text.startswith(phrase + " "):
            return phrase
    return None


def classify(line: str) -> list:
    """The coloured parts of one line (`Span`s, in order, not overlapping)."""
    text = line.rstrip("\r\n")
    stripped = text.lstrip()
    if not stripped:
        return []
    lead = len(text) - len(stripped)
    if stripped.startswith("#!"):
        return [Span(lead, len(text), "header")]
    if stripped.startswith("#"):
        return [Span(lead, len(text), "comment")]
    if stripped.startswith("|"):
        return _text_line(text, lead)
    t = _tables()
    phrase = _first_phrase(stripped, t["ordered"])
    spans = []
    rest = lead
    if phrase is not None:
        rest = lead + len(phrase)
        spans.append(Span(lead, rest, t["starts"][phrase]))
    end = len(text)
    found = _EXTRAS.search(text, rest)
    if found:
        spans_extras = Span(found.start(1), found.end(1), "extras")
        end = found.start(1)
    else:
        spans_extras = None
    spans.extend(_tokens(text, rest, end, t))
    if spans_extras:
        spans.append(spans_extras)
    return sorted(spans, key=lambda s: s.start)


def _text_line(text: str, lead: int) -> list:
    last = text.rstrip().rfind("|")
    if last <= lead:                                         # `|` alone, or an unfinished text line: only the bar
        return [Span(lead, lead + 1, "textbar")]
    spans = [Span(lead, lead + 1, "textbar")]
    position = lead + 1
    for code in _MESSAGE_CODE.finditer(text, lead + 1, last):
        if code.start() > position:
            spans.append(Span(position, code.start(), "text"))
        spans.append(Span(code.start(), code.end(), "code"))
        position = code.end()
    if position < last:
        spans.append(Span(position, last, "text"))
    spans.append(Span(last, last + 1, "textbar"))
    return spans


def _tokens(text: str, start: int, end: int, t: dict) -> list:
    """Strings, argument names, numbers, operators, named values and words in text[start:end]."""
    spans, position = [], start
    patterns = (("string", _STRING), ("argument", _ARGUMENT), ("number", _NUMBER), ("operator", _OPERATOR),
                ("word", t["words"]), ("identifier", _IDENTIFIER))
    cache = {}                         # kind -> its next match from some earlier position (None: no more matches)
    while position < end:
        best = None
        for kind, pattern in patterns:
            found = cache.get(kind, False)
            if found is False or (found is not None and found.start() < position):
                # a match that starts at or after the position is still the next one: it is searched for only again
                # when the position has passed it (so a long line is scanned once per pattern, not once per token)
                found = pattern.search(text, position, end)
                while found is not None and found.end() == found.start():
                    found = pattern.search(text, found.end() + 1, end) if found.end() < end else None
                cache[kind] = found
            if found is not None and (best is None or found.start() < best[0].start()):
                best = (found, kind)
        if best is None:
            break
        found, kind = best
        if kind == "identifier":
            kind = "value" if found.group() in t["values"] else None
        if kind is not None:
            spans.append(Span(found.start(), found.end(), kind))
        position = found.end()
    return spans


# -- the preview of a text change ---------------------------------------------------------------------------

_DIFF_HEADING = re.compile(r"^\S.*: \d+ added, \d+ removed$")
_WARNING_STARTS = ("  Warning:", "These texts cannot be applied:", "This plan cannot be applied:", "Nothing was written.")
_DIFF_PREFIX = 6                                          # `report.render_text_plan` writes "    " and then "+ ", "- " or "  "


def diff_line_kind(line: str) -> str | None:
    """"added" or "removed" for a line of a preview that the change adds or takes away, else None."""
    if line.startswith("    + "):
        return "added"
    if line.startswith("    - "):
        return "removed"
    return None


def classify_preview(line: str) -> list:
    """The coloured parts of one line of a text preview: the + and - of a change, the command after it as in the
    editor, the heading of each changed list and the warnings. A line it does not know has no spans."""
    kind = diff_line_kind(line)
    if kind is not None:
        spans = [Span(4, 5, "diff_" + kind)]
        spans.extend(Span(s.start + _DIFF_PREFIX, s.end + _DIFF_PREFIX, s.kind) for s in classify(line[_DIFF_PREFIX:]))
        return spans
    if line.startswith(_WARNING_STARTS):
        return [Span(len(line) - len(line.lstrip()), len(line.rstrip()), "warning")]
    if _DIFF_HEADING.match(line):
        return [Span(0, len(line.rstrip()), "diff_heading")]
    if line.startswith("      ") and line.strip():          # an unchanged line shown for context
        return classify(line)
    return []


# -- the words that differ inside a changed line ---------------------------------------------------------------

_TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
_WORD_DIFF_MAX = 2000                                      # a longer line is tinted as a whole: matching it costs too much
_TOKENS_MAX = 150                                          # so is a line of more words and signs than this (spaces count)
_WORK_MAX = 150_000                                        # the most (old tokens x new tokens) summed over one preview
_SIMILAR = 0.5                                             # below this a pair of lines is a different command, not an edit


def word_marks(lines: list) -> dict:
    """{index of a preview line: [(start, end), ...]}: the characters of a changed line that differ from the line it
    replaces, like the darker part of a changed line in Git. A run of removed lines followed by a run of added lines
    is paired one to one (first with first); a pair that has little in common is left alone, because then the whole
    line is the change. Lines it does not pair have no entry."""
    marks = {}
    budget = [_WORK_MAX]
    i, n = 0, len(lines)
    while i < n:
        if diff_line_kind(lines[i]) != "removed":
            i += 1
            continue
        removed = []
        while i < n and diff_line_kind(lines[i]) == "removed":
            removed.append(i)
            i += 1
        added = []
        while i < n and diff_line_kind(lines[i]) == "added":
            added.append(i)
            i += 1
        for old, new in zip(removed, added):
            pair = _pair_marks(lines[old][_DIFF_PREFIX:], lines[new][_DIFF_PREFIX:], budget)
            if pair is not None:
                for index, spans in ((old, pair[0]), (new, pair[1])):
                    if spans:
                        marks[index] = [(s + _DIFF_PREFIX, e + _DIFF_PREFIX) for s, e in spans]
    return marks


def _pair_marks(old: str, new: str, budget: list):
    if len(old) > _WORD_DIFF_MAX or len(new) > _WORD_DIFF_MAX:
        return None
    a, b = _TOKEN.findall(old), _TOKEN.findall(new)
    work = len(a) * len(b)
    if len(a) > _TOKENS_MAX or len(b) > _TOKENS_MAX or work > budget[0]:
        return None                                        # the whole line is tinted, as before
    budget[0] -= work
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if matcher.ratio() < _SIMILAR:
        return None
    where_a, where_b = [0], [0]
    for t in a:
        where_a.append(where_a[-1] + len(t))
    for t in b:
        where_b.append(where_b[-1] + len(t))
    old_spans, new_spans = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if i2 > i1:
            _add(old_spans, where_a[i1], where_a[i2])
        if j2 > j1:
            _add(new_spans, where_b[j1], where_b[j2])
    return old_spans, new_spans


def _add(spans: list, start: int, end: int) -> None:
    if spans and spans[-1][1] == start:
        spans[-1] = (spans[-1][0], end)
    else:
        spans.append((start, end))


# -- Qt counts UTF-16 units, Python counts characters ----------------------------------------------------------

def to_utf16(text: str, index: int) -> int:
    """The UTF-16 offset of a character index (a character outside the basic plane, such as an emoji, is two units)."""
    return index + sum(1 for c in text[:index] if ord(c) > 0xFFFF)


def utf16_map(text: str) -> list:
    """`map[i]` is the UTF-16 offset of character index i, for every i up to len(text): one pass for a whole line."""
    offsets, units = [0], 0
    for c in text:
        units += 2 if ord(c) > 0xFFFF else 1
        offsets.append(units)
    return offsets


def from_utf16(text: str, offset: int) -> int:
    """The character index of a UTF-16 offset."""
    units = 0
    for index, c in enumerate(text):
        if units >= offset:
            return index
        units += 2 if ord(c) > 0xFFFF else 1
    return len(text)


# -- indentation ----------------------------------------------------------------------------------------------

def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _line_kind(line: str) -> str | None:
    """"open", "divide", "close" or None for a line, by its first words (text lines, comments and `file` are None)."""
    stripped = line.strip()
    if not stripped or stripped[0] in "#|":
        return None
    t = _tables()
    phrase = _first_phrase(stripped, sorted(t["opens"] | t["dividers"] | t["closes"] | set(t["conditional"]),
                                            key=len, reverse=True))
    if phrase is None:
        return None
    if phrase in t["conditional"]:
        flags = t["conditional"][phrase]
        fields = re.split(r"\s@\{", stripped, maxsplit=1)[0].split()           # not what a note inside @{...} says
        return "open" if any(flag in fields for flag in flags) else None
    if phrase in t["dividers"]:
        return "divide"
    if phrase in t["closes"]:
        return "close"
    return "open"


def _is_text_command(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and _first_phrase(stripped, TEXT_COMMANDS) is not None


def closer_indent(above: list, line: str) -> int | None:
    """Where a closing or dividing line belongs: the indent of the line that opened its part. None when the line is
    not a closer or divider, or no opener is found above it."""
    kind = _line_kind(line)
    if kind not in ("close", "divide"):
        return None
    depth = 0
    for earlier in reversed(above):
        k = _line_kind(earlier)
        if k == "close":
            depth += 1
        elif k == "open":
            if depth == 0:
                return indent_of(earlier)
            depth -= 1
    return None


def next_indent(lines: list) -> int:
    """The indent for a new line after `lines[-1]` (already placed where it belongs)."""
    last = lines[-1]
    kind = _line_kind(last)
    base = indent_of(last)
    if kind in ("open", "divide") or _is_text_command(last):
        return base + WIDTH
    return base


def enter(lines_before: list, current: str) -> tuple:
    """What Enter does at the end of `current` (the line being left): (the text that line becomes, the indent of the
    new line). A closing or dividing line moves back to where its part began; a blank line is left as it is."""
    placed = current
    if current.strip():
        target = closer_indent(lines_before, current)
        if target is not None and target != indent_of(current):
            placed = " " * target + current.lstrip(" ")
    return placed, next_indent([*lines_before, placed]) if placed.strip() else indent_of(current)


def tab_stop(column: int) -> int:
    """How many spaces a Tab inserts at a column: up to the next multiple of the width."""
    return WIDTH - (column % WIDTH)


def dedent_amount(line: str) -> int:
    """How many leading spaces Shift+Tab removes from a line (up to one width, never into the text)."""
    return min(WIDTH, indent_of(line)) if indent_of(line) % WIDTH == 0 else indent_of(line) % WIDTH
