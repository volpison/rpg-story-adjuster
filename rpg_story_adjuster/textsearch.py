"""Find and replace in the printed text of several files. Pure: texts in, matches or new texts out; nothing is read
from or written to disk. The window prints the text of every file (`printer.print_file`), looks here for a word, and
hands the replaced texts to the text plan, so a replacement is checked, previewed, applied and undone like any other
text edit.

Where it looks. By default only inside the text lines of the printout (`|...|`: what a message says, a comment, a
script line). With `everywhere=True` it looks in every line of a command too (names, speakers, choices), but never
in the file header, the `#` lines, or the lines that name a file, event, common event, troop or page, because those
tie the text to the data it came from.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# lines that give the text its place: never searched
_STRUCTURE = re.compile(r'^\s*(?:#|file\s|end (?:file|event|page|common event|troop)\b)')
_OWNER = re.compile(r'^\s*(?P<word>event|common event|troop)\s+(?P<number>\d+)(?:\s+(?P<name>".*"))?\s*$')
_PAGE = re.compile(r'^\s*page\s+(?P<number>\d+)\s*$')

# Slots. The explorer's tree gives one row to all the events (or troops) of a file that have the same number and the
# same name, in the order of their first appearance, and lists their pages one after the other. A match carries the
# position of its row (`owner_slot`) and of its page in that row (`page_slot`) so that a window can find it again.

LIMIT = 5000                                     # matches listed at most (the count says when there were more)


@dataclass(frozen=True)
class Match:
    file: str                                    # "Map014.json"
    line: int                                    # 1-based, in the printed text of the file
    start: int                                   # columns of the match in that line
    end: int
    text: str                                    # the line as printed
    where: str                                   # "event 3 \"Innkeeper\" · page 1" (or "" when above any event)
    owner: int = 0                               # the number of that event, common event or troop (0: none)
    page: int = 0                                # the page number (0: a common event has no pages)
    owner_slot: int = 0                          # which owner of the file it is, as the tree lists them (see below)
    page_slot: int = 0                           # which page of that owner (all its pages, in order)

    @property
    def key(self) -> tuple:
        return (self.file, self.line, self.start)

    @property
    def shown(self) -> str:
        """The line, trimmed of its indentation, for a list."""
        return self.text.strip()


@dataclass(frozen=True)
class Search:
    matches: tuple
    total: int                                   # all there are (the list stops at LIMIT)
    files: int                                   # files with at least one match

    @property
    def truncated(self) -> bool:
        return self.total > len(self.matches)


def pattern(needle: str, match_case: bool = False, whole_word: bool = False) -> re.Pattern:
    """The regular expression for a plain word or phrase (nothing in `needle` is a pattern). Whole word means that
    no letter, digit or underscore touches either end of the match."""
    if not needle:
        raise ValueError("Type what to look for.")
    body = re.escape(needle)
    if whole_word:
        body = r"(?<!\w)" + body + r"(?!\w)"
    return re.compile(body, 0 if match_case else re.IGNORECASE)


def _span(line: str, everywhere: bool):
    """The columns of a line that may be searched, or None when none may."""
    if _STRUCTURE.match(line) or _OWNER.match(line) or _PAGE.match(line):
        return None
    stripped = line.strip()
    if len(stripped) >= 2 and stripped.startswith("|") and stripped.endswith("|"):
        first = line.index("|")
        return first + 1, line.rindex("|")
    return (0, len(line)) if everywhere and stripped else None


def _scan(texts: dict, needle: str, match_case: bool, whole_word: bool, everywhere: bool):
    """Every match, in the order of the files given and of the lines."""
    regex = pattern(needle, match_case, whole_word)
    for file, text in texts.items():
        where = ""
        owner = ""
        owner_number = page_number = owner_slot = page_slot = 0
        groups: dict = {}                            # (word, number, name) -> its slot: the tree puts owners with the
        pages_seen: dict = {}                        # same number and name into one row, whose pages follow each other
        for number, line in enumerate(text.split("\n"), 1):
            found = _OWNER.match(line)
            if found:
                owner = f"{found['word']} {found['number']}" + (f" {found['name']}" if found["name"] else "")
                where, owner_number, page_number = owner, int(found["number"]), 0
                owner_slot = groups.setdefault((found["word"], owner_number, found["name"]), len(groups))
                continue
            found = _PAGE.match(line)
            if found:
                where = f"{owner} \u00b7 page {found['number']}" if owner else f"page {found['number']}"
                page_number = int(found["number"])
                page_slot = pages_seen.get(owner_slot, 0)
                pages_seen[owner_slot] = page_slot + 1
                continue
            span = _span(line, everywhere)
            if span is None:
                continue
            low, high = span
            for hit in regex.finditer(line, low, high):
                if hit.end() > hit.start():
                    yield Match(file, number, hit.start(), hit.end(), line, where, owner_number, page_number, owner_slot, page_slot)


def find(texts: dict, needle: str, match_case: bool = False, whole_word: bool = False,
         everywhere: bool = False) -> Search:
    """Where `needle` is in the texts ({file name: printed text}). Raises ValueError for an empty needle."""
    matches, total, files = [], 0, set()
    for match in _scan(texts, needle, match_case, whole_word, everywhere):
        total += 1
        files.add(match.file)
        if len(matches) < LIMIT:
            matches.append(match)
    return Search(tuple(matches), total, len(files))


def replace(texts: dict, needle: str, replacement: str, match_case: bool = False, whole_word: bool = False,
            everywhere: bool = False, skip=frozenset()) -> dict:
    """The texts that change, as {file name: new text}: every match whose `key` is not in `skip` is replaced by
    `replacement`, exactly as typed (a backslash in it is a backslash). Raises ValueError for an empty needle or a
    replacement with a line break, which a printed line cannot hold."""
    if "\n" in replacement or "\r" in replacement:
        raise ValueError("The replacement cannot have a line break. Replace line by line instead.")
    by_file: dict = {}
    for match in _scan(texts, needle, match_case, whole_word, everywhere):
        if match.key not in skip:
            by_file.setdefault(match.file, {}).setdefault(match.line, []).append(match)
    changed = {}
    for file, lines in by_file.items():
        parts = texts[file].split("\n")
        for number, hits in lines.items():
            line = parts[number - 1]
            for hit in sorted(hits, key=lambda m: m.start, reverse=True):      # from the right: columns stay valid
                line = line[:hit.start] + replacement + line[hit.end:]
            parts[number - 1] = line
        changed[file] = "\n".join(parts)
    return changed


# -- find inside one text (the find box of the editor) -----------------------------------------------------------

@dataclass(frozen=True)
class Step:
    """Where a find box stands in one text: the place to select (columns of the whole text, or None), its number
    (1-based, 0 when none is selected) and how many places the text has."""
    span: tuple | None
    number: int
    total: int


def occurrences(text: str, needle: str, match_case: bool = False, whole_word: bool = False) -> list:
    """Every (start, end) of `needle` in `text`, in order, over all of it (headings and `#` lines too: this is the
    find box of an editor, which looks at what the person sees). An empty needle has none."""
    if not needle:
        return []
    return [m.span() for m in pattern(needle, match_case, whole_word).finditer(text)]


def step(text: str, needle: str, start: int, end: int, backwards: bool = False, match_case: bool = False,
         whole_word: bool = False, stay: bool = False) -> Step:
    """The place to go to from a selection `start`..`end` (equal when there is only a cursor), wrapping round at the
    ends of the text. Forward: the first place that begins at or after the end of the selection; backwards: the last
    place that ends at or before its start. `stay=True` (typing in the box) keeps a place that is already selected,
    or else the first one that begins at or after the start of the selection."""
    spans = occurrences(text, needle, match_case, whole_word)
    if not spans:
        return Step(None, 0, 0)
    if stay:
        for number, span in enumerate(spans, 1):
            if span[0] >= start:
                return Step(span, number, len(spans))
        return Step(spans[0], 1, len(spans))
    if backwards:
        for number in range(len(spans), 0, -1):
            if spans[number - 1][1] <= start:
                return Step(spans[number - 1], number, len(spans))
        return Step(spans[-1], len(spans), len(spans))
    for number, span in enumerate(spans, 1):
        if span[0] >= end:
            return Step(span, number, len(spans))
    return Step(spans[0], 1, len(spans))


def position(text: str, needle: str, start: int, end: int, match_case: bool = False, whole_word: bool = False) -> Step:
    """Where a selection `start`..`end` stands among the places, without going anywhere: the number of the place that
    is exactly selected (0 when none is) and how many there are. For a count that must follow the text as it changes."""
    spans = occurrences(text, needle, match_case, whole_word)
    number = next((n for n, span in enumerate(spans, 1) if span == (start, end)), 0)
    return Step(None, number, len(spans))
